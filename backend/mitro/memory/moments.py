"""Moments: bring an earlier thought of the reader back at the page where it belongs.

When the reader reaches a page, free steps look for thoughts that are close to it. Only when there
are some, one small call says whether one of them truly belongs there: the page answers a question
of the reader, shows again what they noticed, or speaks against what they thought. Most pages have
no moment, and a wrong one is worse than none.

The reply only points. The app shows the exact words of the book and of the reader, and no sentence
of the model is shown or saved. Reading never waits for this and never sees an error from it.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import psycopg

from mitro import events
from mitro.ai.limits import enforce_limits
from mitro.ai.prompts import MOMENT_PROMPT, load
from mitro.ai.sarvam import HOLD_MOMENT, CallLog, SarvamClient, SarvamError
from mitro.ai.validation import locate_quote
from mitro.db import Connection, Database
from mitro.errors import ApiError, not_found
from mitro.memory import insights, own_words, recall, writer
from mitro.memory.fresh import resting
from mitro.memory.pick import inert, note_blocks
from mitro.memory.reach import REACH, STATEMENTS
from mitro.memory.recall import Recalled
from mitro.reading.books import get_book

logger = logging.getLogger(__name__)

# No set measured these numbers. They keep moments rare and cheap.
READ = 6  # The passages that the reader has just read.
APART = 8  # Passages between two paid looks.
MAX_LOOKS = 4  # Paid looks in one session.
MAX_MOMENTS = 2  # Shown in one session.
REST_DAYS = 14  # A thought that was shown stays away for so long.
MAX_NOTES = 4
MAX_NEAR = 12  # The closest ones, before the rules that need more than one query.
MAX_CHARS = 9000  # Of the passages in one call. The newest ones go first.
MAX_OUTPUT_TOKENS = 300
SECONDS = 4.0
MIN_WORDS, MAX_WORDS, MAX_QUOTE = 4, 25, 400
# "I wonder if she ever will." is a question without its mark. The note of the memory says so.
WONDERS = re.compile(r"(?:Asks|Asked|Wonders|Wondered|Wants to know)\b")


@dataclass(frozen=True, slots=True)
class Note:
    memory_id: UUID
    words: str
    about: str | None
    asked: bool  # The reader asked this, and did not state it.
    after_seq: int  # How far the reader had read when they said it. Up to there, nothing is new.


@dataclass(frozen=True, slots=True)
class Look:
    """One place that is paid for, with what the model sees."""

    id: UUID
    passages: list[dict[str, Any]]
    notes: list[Note]


@dataclass(frozen=True, slots=True)
class Found:
    note: Note
    relation: str
    passage_id: UUID
    quote: str


async def find(
    db: Database, sarvam: SarvamClient, reader_id: UUID, book_id: UUID, seq: int, session_id: UUID
) -> dict[str, Any] | None:
    """The moment of this place, or None. A failure is also None: the reader only wants to read."""
    if not sarvam.settings.memory_enabled or events.without_memory.get():
        return None
    async with db.reader_tx(reader_id) as conn:
        book = await get_book(conn, reader_id, book_id)
        if seq > (book["furthest_seq"] or 0) or not await _remembers(
            conn, reader_id, book_id, session_id
        ):
            return None
        if known := await _known(conn, reader_id, book_id, seq):
            return known
        if not await _may_look(conn, reader_id, book_id, seq, session_id):
            return None
        passages = await _passages(conn, book_id, seq)
        notes = await _notes(conn, reader_id, book_id, passages, session_id)
    if not notes:
        return None

    log = CallLog(ends_at=time.monotonic() + SECONDS)
    look = await _claim(db, sarvam, log, reader_id, book_id, seq, session_id, passages, notes)
    if look is None:
        return None
    failed, found = True, None
    try:
        async with asyncio.timeout(SECONDS):
            found = await _ask(sarvam, log, look)
        failed = False
    except (SarvamError, TimeoutError):
        logger.info("moment: the service did not answer in time")
    finally:
        moment_id = await _close(
            db, log, reader_id, book_id, seq, session_id, look, found, failed=failed
        )
    if moment_id is None:
        return None
    async with db.reader_tx(reader_id) as conn:
        return await _known(conn, reader_id, book_id, seq)


async def dismiss(conn: Connection, reader_id: UUID, moment_id: UUID) -> None:
    """The row stays, so that this thought does not come back beside a page."""
    result = await conn.execute(
        "update memory_moments set dismissed_at = coalesce(dismissed_at, clock_timestamp())"
        " where reader_id = %s and id = %s and memory_id is not null",
        (reader_id, moment_id),
    )
    if not result.rowcount:
        raise not_found("This moment")


async def _remembers(conn: Connection, reader_id: UUID, book_id: UUID, session_id: UUID) -> bool:
    """The session is known and uses memory. The limits count for each session."""
    row = await (
        await conn.execute(
            "select 1 as found from reading_sessions where id = %s and reader_id = %s"
            " and book_id = %s and not without_memory",
            (session_id, reader_id, book_id),
        )
    ).fetchone()
    return row is not None


async def _known(
    conn: Connection, reader_id: UUID, book_id: UUID, seq: int
) -> dict[str, Any] | None:
    """The saved moment of this place, while its thought is still what the reader thinks."""
    row = await (
        await conn.execute(
            "select o.id, o.relation, o.seq, o.passage_id, o.quote, o.memory_id"
            " from memory_moments o join memories m on m.id = o.memory_id"
            " where o.reader_id = %s and o.book_id = %s and o.seq = %s and o.dismissed_at is null"
            f" and m.status = 'active' and {_IS_OPEN} order by o.created_at desc limit 1",
            (reader_id, book_id, seq),
        )
    ).fetchone()
    if row is None or row["memory_id"] in await insights.newer(conn, reader_id):
        return None
    page = (await insights.pages(conn, reader_id, [row["memory_id"]])).get(row.pop("memory_id"))
    return {**row, "page": page} if page else None


async def _may_look(
    conn: Connection, reader_id: UUID, book_id: UUID, seq: int, session_id: UUID
) -> bool:
    """No look was near this place, and the session has not had enough of them."""
    row = await (
        await conn.execute(
            "select count(*) filter (where book_id = %(book)s and abs(seq - %(seq)s) < %(apart)s)"
            "   as near, count(*) filter (where session_id = %(session)s) as looks,"
            " count(memory_id) filter (where session_id = %(session)s) as shown"
            " from memory_moments where reader_id = %(reader)s",
            {
                "reader": reader_id,
                "book": book_id,
                "seq": seq,
                "apart": APART,
                "session": session_id,
            },
        )
    ).fetchone()
    assert row is not None
    return not row["near"] and row["looks"] < MAX_LOOKS and row["shown"] < MAX_MOMENTS


async def _passages(conn: Connection, book_id: UUID, seq: int) -> list[dict[str, Any]]:
    rows = await (
        await conn.execute(
            "select p.id, p.seq, p.content, c.title as chapter_title from passages p"
            " join chapters c on c.id = p.chapter_id"
            " where p.book_id = %s and p.seq between %s and %s order by p.seq desc",
            (book_id, seq - READ + 1, seq),
        )
    ).fetchall()
    kept, size = [], 0
    for row in rows:
        size += len(row["content"])
        if kept and size > MAX_CHARS:
            break
        kept.append(row)
    return kept[::-1]


# Every statement behind the memory `m` is on a page that the reader has reached.
_IS_OPEN = f"""not exists (
    select 1 from reader_events e join passages p on p.id = e.passage_id
    left join reading_progress g on g.reader_id = m.reader_id and g.book_id = p.book_id
    where e.event_id = any({STATEMENTS}) and g.completed_at is null
      and p.seq > coalesce(g.furthest_seq, 0))"""


async def _notes(
    conn: Connection,
    reader_id: UUID,
    book_id: UUID,
    passages: Sequence[dict[str, Any]],
    session_id: UUID,
) -> list[Note]:
    """The thoughts closest to these passages that can come back here. Nothing of this is paid.

    A thought of this session comes back only when it is from an earlier chapter: the reader still
    knows what they said a page ago. Only pages that were not read yet when they said it count. So
    words about this place or from after it never come back here.
    """
    if not passages:
        return []
    rows = await (
        await conn.execute(
            f"""
            select m.id, m.text, w.reach as after_seq
            from memories m cross join lateral (
              select max(coalesce({REACH}, 0)) as reach,
                bool_and(p.id is not null and p.chapter_id <> here.chapter_id) filter (
                  where e.session_id = %(session)s or e.created_at >= here.started_at) as back
              from (select c.chapter_id, s.started_at from passages c, reading_sessions s
                where c.book_id = %(book)s and c.seq = %(seq)s and s.id = %(session)s) here
              cross join reader_events e left join passages p on p.id = e.passage_id
              where e.event_id = any({STATEMENTS})
            ) w cross join lateral (
              select max(1 - (p.embedding operator(extensions.<=>) m.embedding)) as similarity
              from passages p where p.book_id = %(book)s and p.embedding is not null
                and p.seq = any(%(read)s) and p.seq > w.reach
            ) s
            where m.reader_id = %(reader)s and m.status = 'active' and m.kind <> 'preference'
              and m.embedding is not null and s.similarity >= %(near)s
              and (m.book_id <> %(book)s or w.back is not false)
              and {_IS_OPEN}
              and not exists (select 1 from memory_moments o where o.memory_id = m.id
                and (o.dismissed_at is not null
                  or o.created_at > now() - make_interval(days => %(rest)s)))
            order by s.similarity desc, m.id limit %(most)s
            """,
            {
                "reader": reader_id,
                "book": book_id,
                "session": session_id,
                "seq": passages[-1]["seq"],
                "read": [p["seq"] for p in passages],
                "near": recall.MIN_SIMILARITY,
                "rest": REST_DAYS,
                "most": MAX_NEAR,
            },
        )
    ).fetchall()
    if not rows:
        return []
    ids = [row["id"] for row in rows]
    # What the reader thinks now is not in an older view, nor in one that waiting words can change.
    gone = {*await insights.newer(conn, reader_id), *await resting(conn, reader_id, ids)}
    said = await own_words.load(conn, reader_id, ids)
    return [
        Note(
            row["id"],
            own["words"],
            own["about"],
            own["event_type"] == "QUESTION_ASKED" or bool(WONDERS.match(row["text"])),
            row["after_seq"],
        )
        for row in rows
        if row["id"] not in gone and (own := said.get(row["id"]))
    ][:MAX_NOTES]


async def _claim(
    db: Database,
    sarvam: SarvamClient,
    log: CallLog,
    reader_id: UUID,
    book_id: UUID,
    seq: int,
    session_id: UUID,
    passages: list[dict[str, Any]],
    notes: list[Note],
) -> Look | None:
    """Write the look before the call, so that two requests for one place pay once."""
    try:
        async with db.writer_tx(reader_id) as conn:
            await writer.lock(conn, reader_id)
            if not await _may_look(conn, reader_id, book_id, seq, session_id):
                return None
            row = await _write(conn, reader_id, book_id, seq, session_id, None)
            await enforce_limits(conn, reader_id, sarvam, log, HOLD_MOMENT)
    except ApiError:  # The limit for paid calls. The place stays free for a later visit.
        return None
    return Look(row, passages, notes)


async def _write(
    conn: Connection,
    reader_id: UUID,
    book_id: UUID,
    seq: int,
    session_id: UUID,
    found: Found | None,
) -> UUID:
    row = await (
        await conn.execute(
            "insert into memory_moments (reader_id, book_id, session_id, seq, memory_id,"
            " passage_id, relation, quote) values (%s, %s, %s, %s, %s, %s, %s, %s) returning id",
            (
                reader_id,
                book_id,
                session_id,
                seq,
                found and found.note.memory_id,
                found and found.passage_id,
                found and found.relation,
                found and found.quote,
            ),
        )
    ).fetchone()
    assert row is not None
    return row["id"]


async def _close(
    db: Database,
    log: CallLog,
    reader_id: UUID,
    book_id: UUID,
    seq: int,
    session_id: UUID,
    look: Look,
    found: Found | None,
    *,
    failed: bool,
) -> UUID | None:
    """Save the cost, and put the moment in the place of the look. A look that failed goes."""
    async with db.writer_tx(reader_id) as conn:
        await log.save(conn, reader_id)
        if not failed and found is None:
            return None
        await writer.lock(conn, reader_id)
        gone = await conn.execute(
            "delete from memory_moments where id = %s and reader_id = %s", (look.id, reader_id)
        )
        if found is None or not gone.rowcount:  # The reader deleted this history meanwhile.
            return None
        try:
            async with conn.transaction():
                return await _write(conn, reader_id, book_id, seq, session_id, found)
        except psycopg.Error:  # The thought was changed or deleted during the call.
            await _write(conn, reader_id, book_id, seq, session_id, None)
            return None


async def _ask(sarvam: SarvamClient, log: CallLog, look: Look) -> Found | None:
    shown = [
        f'<passage ref="P{i}" chapter="{inert(p["chapter_title"])}">\n{inert(p["content"])}\n'
        "</passage>"
        for i, p in enumerate(look.passages, start=1)
    ]
    notes = [
        Recalled(n.memory_id, "episodic", n.words, words=n.words, about=n.about) for n in look.notes
    ]
    found: Found | None = None
    # Most looks end after one call. A moment needs the same verdict two times: a wrong one is worse
    # than none, and in the live runs a wrong one did not come back.
    for _ in range(2):
        reply = await sarvam.chat(
            [
                {"role": "system", "content": load(MOMENT_PROMPT)},
                {"role": "user", "content": "\n\n".join([*shown, note_blocks(notes)])},
            ],
            log,
            prompt_version=MOMENT_PROMPT,
            max_tokens=MAX_OUTPUT_TOKENS,
        )
        again = read_reply(reply, look.passages, look.notes)
        if again is None or (
            found and (found.note, found.relation) != (again.note, again.relation)
        ):
            return None
        found = found or again
    return found


_VERDICT = re.compile(r"^\W*(M\d{1,2})\b.*\b(ANSWERS|ECHOES|AGAINST)\W*$", re.MULTILINE)
_QUOTE = re.compile(r"^\W*QUOTE\b[^:\n]*:(.+)$", re.MULTILINE)


def read_reply(
    reply: str, passages: Sequence[dict[str, Any]], notes: Sequence[Note]
) -> Found | None:
    """The one relation with its proof. Anything unclear is no moment.

    The words must stand in one passage that was new to the reader after they had this thought.
    """
    verdicts, quotes = _VERDICT.findall(reply), _QUOTE.findall(reply)
    if len(verdicts) != 1:
        return None
    ref, relation = verdicts[0][0], verdicts[0][1].lower()
    note = {f"M{i}": note for i, note in enumerate(notes, start=1)}.get(ref)
    if note is None:
        return None
    # Only a question gets an answer, and a question says nothing that a page can speak against.
    if relation == "answers" and not (note.asked or "?" in note.words):
        return None
    if relation == "against" and note.asked:
        return None
    for said in quotes:
        for passage in passages:
            if passage["seq"] <= note.after_seq:
                continue
            quote = exact(said, passage["content"], note.words)
            if quote and len(quote) <= MAX_QUOTE:
                return Found(note, relation, passage["id"], quote)
    return None


def exact(said: str, text: str, words: str) -> str:
    """The words of the book in this quote, or "". The model often copies a whole long sentence, or
    joins two parts and leaves out what stands between them. Then the whole clauses count that do
    stand in the text: those with the most words of the note, and of those the last ones."""
    known = set(re.findall(r"\w{4,}", words.lower()))
    if (whole := locate_quote(said, text)) and MIN_WORDS <= len(whole.split()) <= MAX_WORDS:
        return whole
    ends = [0, *(m.end() for m in re.finditer(r"[.;:!?—]+[”’\"')]*\s*", said)), len(said)]
    parts = [
        found
        for i, start in enumerate(ends)
        for end in ends[i + 1 :]
        if MIN_WORDS <= len(said[start:end].split()) <= MAX_WORDS
        and (found := locate_quote(said[start:end].strip(), text))
    ]
    # `max` gives the first of the best ones, so the list is read from its end.
    return max(
        reversed(parts),
        key=lambda part: len(known & set(re.findall(r"\w{4,}", part.lower()))),
        default="",
    )
