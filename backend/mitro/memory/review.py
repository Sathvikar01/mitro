"""Look back: compare the memories of several finished sessions, and only suggest.

`dream.py` reads each event one time, so two notes from sessions weeks apart may never be looked
at together again. A review reads the memories that are new since the last one, and those closest
to them. It writes which of them repeat an idea, say the same or show a change of view. No memory,
correction or checkpoint changes: a suggestion is only a link between memories.

One run is for one reader and one book, or for the memories of different books (`across`). It has
one call for the suggestions and one that checks them, outside a transaction. It starts after the
words of a session are read. If it fails, nothing counts as read, and a later one tries again.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg

from mitro.ai.limits import enforce_limits
from mitro.ai.prompts import REVIEW_PROMPT, load
from mitro.ai.retrieval import leaked_names
from mitro.ai.sarvam import HOLD_REVIEW, CallLog, SarvamClient, SarvamError
from mitro.ai.validation import latin_names
from mitro.db import Connection, Database
from mitro.errors import ApiError
from mitro.memory import gate, meaning, writer
from mitro.memory.dream import LEASE, MAX_FAILURES, RETRY_AFTER, Outcome
from mitro.memory.gate import BadLayout, Rejected
from mitro.memory.links import EVIDENCE_IS_OPEN

logger = logging.getLogger(__name__)

# The run that made the memories of one session has compared them with each other and with older
# ones. Two sessions are the least that a look back can add something to. Words outside a session,
# such as a correction, count as one session for each day.
MIN_SESSIONS = 2
MAX_CHANGED = 12  # New memories in one run. The others wait for the next one.
NEAREST = 3  # Older memories for each new one.
MAX_SOURCES = 3  # Statements for each memory, the newest first.
MAX_CHARS = 9000  # Of all memories and statements together. A statement is never cut.
MAX_SUGGESTIONS = 5
MAX_TOGETHER = 5  # Memories in one suggestion.
MAX_PAIRS = 16
MAX_OUTPUT_TOKENS = 1400  # With one line for each pair.

# How the reason starts. The model sometimes explained a conflict and called it a duplicate.
STARTS: dict[str, str] = {
    "repeat": r"(?:Both|All)\b",
    "duplicate": r"(?:Both|All)\b",
    "conflict": r"The earlier\b",
}

# What the reader wrote in the event `e`. A wish and a highlight say nothing about the story.
_WORDS = """nullif(btrim(case e.event_type when 'QUESTION_ASKED' then e.payload ->> 'question'
  when 'ANNOTATION_CREATED' then e.payload ->> 'note'
  when 'REFLECTION_RECORDED' then e.payload ->> 'text'
  when 'MEMORY_CORRECTED' then e.payload ->> 'text' end), '')"""
# The statements behind the sentence of the memory `m`. A new version also keeps the evidence of the
# older one, and that can say the opposite. So it is left out here.
_SOURCES = f"""
  from reader_events e where e.reader_id = m.reader_id and e.author = 'reader'
    and e.event_id in (select unnest(m.event_ids)
      union all select s.event_id from memory_support s where s.memory_id = m.id)
    and (m.typed or not exists (select 1 from memories o
      where o.id = m.supersedes_id and o.event_ids @> array[e.event_id]))
    and e.payload ->> 'preset' is null and not e.without_memory and {_WORDS} is not null"""
_PAGE = f"""m.reader_id = %(reader)s and m.status = 'active' and m.kind <> 'preference'
    and {EVIDENCE_IS_OPEN.format(m="m")}"""
# No finished review of this kind has read it, or the reader took it into use again after that. A
# review of one book says nothing about the other books, so the two are counted apart.
_CHANGED = """not exists (select 1 from memory_reviews r where r.reader_id = m.reader_id
    and r.book_id is not distinct from {book} and r.status = 'done'
    and r.read_ids @> array[m.id] and r.started_at > m.updated_at)"""


@dataclass(frozen=True, slots=True)
class Source:
    """One statement of the reader, as the model saw it."""

    event_id: UUID
    event_type: str
    words: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class Page:
    """One memory with the words behind it. `changed`: no finished review has read it."""

    id: UUID
    text: str
    changed: bool
    sources: Sequence[Source]
    book_id: UUID | None = None
    book_title: str = ""

    @property
    def size(self) -> int:
        return len(self.text) + sum(len(s.words) for s in self.sources)


@dataclass(slots=True)
class Batch:
    review_id: UUID | None
    book_id: UUID | None
    book_title: str
    pages: dict[str, Page]
    read: list[UUID]  # The new memories that were shown together with those closest to them.
    across: bool = False  # The memories of different books. Then there is no `book_id`.
    # What the model must compare. Without them it often said NONE and passed over a close pair.
    pairs: Sequence[tuple[str, str]] = ()


@dataclass(frozen=True, slots=True)
class Suggestion:
    kind: str
    refs: tuple[str, ...]
    quotes: tuple[tuple[str, str], ...]
    reason: str


async def review(
    db: Database, sarvam: SarvamClient, reader_id: UUID, *, across: bool = False
) -> Outcome:
    """Look back at one book, when it has enough new memories, or `across` the books of the reader.
    It is safe to call at any time."""
    if not (sarvam.settings.memory_enabled and sarvam.settings.memory_review_enabled):
        return "idle"
    log = CallLog()
    try:
        async with db.writer_tx(reader_id) as conn:
            batch = await _claim(conn, reader_id, sarvam, log, across)
    except ApiError:  # The limit for paid calls. The memories stay unread.
        return "limited"
    if not isinstance(batch, Batch):
        return batch

    error_code = "internal"
    try:
        kept, rejected = screen(await propose(sarvam, log, batch), batch)
        kept = await only_fair(sarvam, log, batch, kept, rejected)
        async with db.writer_tx(reader_id) as conn:
            saved = await _save(conn, reader_id, batch, kept, rejected)
        if saved is None:
            return "busy"
        # Counts and reason codes only: no words of the reader go to the operational log.
        logger.info("memory review %s: %d saved, rejected %s", batch.review_id, saved, rejected)
        return "done"
    except SarvamError as error:
        error_code = f"{error.service}_unavailable"
    except BadLayout:
        log.rows[-1].update(status="invalid_output", error_code="bad_layout")
        error_code = "bad_layout"
    except psycopg.Error as error:
        # For example, the reader deleted a statement in this moment.
        error_code = f"db_{error.sqlstate or 'error'}"
    finally:
        async with db.writer_tx(reader_id) as conn:
            await log.save(conn, reader_id)
            await conn.execute(
                "update memory_reviews set status = 'failed', error_code = %s,"
                " finished_at = clock_timestamp() where id = %s and status = 'running'",
                (error_code, batch.review_id),
            )
    logger.warning("memory review %s failed: %s", batch.review_id, error_code)
    return "failed"


async def _claim(
    conn: Connection, reader_id: UUID, sarvam: SarvamClient, log: CallLog, across: bool
) -> Batch | Outcome:
    """Choose the book whose new memories wait longest, and open a run for it."""
    await writer.lock(conn, reader_id)
    batch = None
    if across:
        batch = _choose(None, "", await _pages(conn, reader_id, None))
    else:
        for book in await _books(conn, reader_id):
            batch = _choose(book["id"], book["title"], await _pages(conn, reader_id, book["id"]))
            if batch:
                break
    if batch is None:
        return "idle"
    await conn.execute(
        "update memory_reviews set status = 'failed', error_code = 'cut_off', finished_at = now()"
        f" where reader_id = %s and status = 'running' and started_at < now() - interval '{LEASE}'",
        (reader_id,),
    )
    failures = await (
        await conn.execute(
            "select count(*) as n from memory_reviews where reader_id = %(reader)s"
            f" and status = 'failed' and started_at > now() - interval '{RETRY_AFTER}'"
            " and started_at > coalesce((select max(started_at) from memory_reviews"
            "   where reader_id = %(reader)s and status = 'done'), '-infinity')",
            {"reader": reader_id},
        )
    ).fetchone()
    if failures and failures["n"] >= MAX_FAILURES:
        return "waiting"
    run = await (
        await conn.execute(
            "insert into memory_reviews (reader_id, book_id, prompt_version, shown)"
            " values (%s, %s, %s, %s) on conflict do nothing returning id",
            (reader_id, batch.book_id, REVIEW_PROMPT, len(batch.pages)),
        )
    ).fetchone()
    if run is None:
        return "busy"
    await enforce_limits(conn, reader_id, sarvam, log, HOLD_REVIEW)
    batch.review_id = run["id"]
    return batch


async def _books(conn: Connection, reader_id: UUID) -> list[dict[str, Any]]:
    """The books with new memories from enough finished sessions, or with a rest that did not fit in
    the last review. That rest is older than the review, and must not wait for another session."""
    return await (
        await conn.execute(
            "select b.id, b.title from memories m join books b on b.id = m.book_id"
            f" cross join lateral (select e.session_id, e.created_at::date as day {_SOURCES}) w"
            " left join reading_sessions s on s.id = w.session_id"
            f" where {_PAGE} and {_CHANGED.format(book='m.book_id')}"
            " and (w.session_id is null or s.ended_at is not null)"
            " group by b.id having count(distinct coalesce(s.id::text, w.day::text))"
            "  >= %(sessions)s or min(m.updated_at) < (select max(r.started_at)"
            "    from memory_reviews r where r.reader_id = %(reader)s and r.book_id = b.id"
            "      and r.status = 'done') order by min(m.updated_at), b.id",
            {"reader": reader_id, "sessions": MIN_SESSIONS},
        )
    ).fetchall()


async def _pages(conn: Connection, reader_id: UUID, book_id: UUID | None) -> list[dict[str, Any]]:
    """The oldest new memories of the book, and those closest to each of them (`near`). Without a
    book: the new memories of all books, and the closest ones of other books."""
    return await (
        await conn.execute(
            f"""
            with page as materialized (
              select m.id, m.text, m.embedding, m.updated_at, m.book_id, b.title,
                {_CHANGED.format(book="%(book)s::uuid")} as changed, w.sources
              from memories m join books b on b.id = m.book_id cross join lateral (
                select jsonb_agg(jsonb_build_object('event_id', x.event_id, 'words', x.words,
                  'event_type', x.event_type, 'created_at', x.created_at)
                  order by x.created_at desc) as sources
                from (select e.event_id, e.event_type, e.created_at, {_WORDS} as words {_SOURCES}
                  order by e.created_at desc limit %(sources)s) x) w
              where {_PAGE} and m.book_id = coalesce(%(book)s::uuid, m.book_id)
                and w.sources is not null
            ), chosen as (
              -- Without a vector, the newest ones are looked at.
              select c.*, array(select p.id from page p where p.id <> c.id
                  and (%(book)s::uuid is not null or p.book_id <> c.book_id)
                order by p.embedding operator(extensions.<=>) c.embedding, p.updated_at desc, p.id
                limit %(nearest)s) as near
              from (select * from page where changed order by updated_at, id limit %(changed)s) c
            )
            select p.id, p.text, p.changed, p.sources, p.book_id, p.title, c.near
            from page p left join chosen c on c.id = p.id
            where c.id is not null or exists (select 1 from chosen o where p.id = any(o.near))
            order by c.updated_at, p.id
            """,
            {
                "reader": reader_id,
                "book": book_id,
                "sources": MAX_SOURCES,
                "nearest": NEAREST,
                "changed": MAX_CHANGED,
            },
        )
    ).fetchall()


def _choose(book_id: UUID | None, title: str, rows: list[dict[str, Any]]) -> Batch | None:
    """Each new memory with those closest to it, as long as they fit. Two of them always go in."""
    pages = {
        row["id"]: Page(
            row["id"],
            row["text"],
            row["changed"],
            [
                Source(
                    UUID(s["event_id"]),
                    s["event_type"],
                    s["words"],
                    datetime.fromisoformat(s["created_at"]),
                )
                for s in row["sources"]
            ],
            row["book_id"],
            row["title"],
        )
        for row in rows
    }
    chosen: dict[UUID, Page] = {}
    read: list[UUID] = []
    for row in rows:
        if not row["near"]:  # Not a new one, or nothing to compare it with.
            continue
        group = [i for i in (row["id"], *row["near"]) if i not in chosen]
        size = sum(pages[i].size for i in (*chosen, *group))
        if chosen and size > MAX_CHARS:
            break
        while len(group) > 2 and size > MAX_CHARS:  # The first group: leave out the farthest.
            size -= pages[group.pop()].size
        chosen |= {i: pages[i] for i in group}
        read.append(row["id"])
    if len(chosen) < 2:
        return None
    refs = {f"M{i}": page for i, page in enumerate(chosen.values(), start=1)}
    names = {page.id: ref for ref, page in refs.items()}
    near = {row["id"]: row["near"] for row in rows if row["id"] in read}
    pairs = dict.fromkeys(  # First the closest one of each new memory, then the second one.
        tuple(sorted((names[one], names[ids[place]]), key=lambda ref: int(ref[1:])))
        for place in range(NEAREST)
        for one, ids in near.items()
        if place < len(ids) and ids[place] in names
    )
    return Batch(
        None, book_id, title, refs, read, book_id is None, [(a, b) for a, b in pairs][:MAX_PAIRS]
    )


async def propose(sarvam: SarvamClient, log: CallLog, batch: Batch) -> list[Suggestion]:
    """One call. A reply that cannot be read is not corrected: this work can wait."""
    raw = await sarvam.chat(
        [
            {"role": "system", "content": load(REVIEW_PROMPT)},
            {"role": "user", "content": user_message(batch)},
        ],
        log,
        prompt_version=REVIEW_PROMPT,
        max_tokens=MAX_OUTPUT_TOKENS,
    )
    return parse(raw)


_TYPE_NAMES = {
    "QUESTION_ASKED": "question",
    "REFLECTION_RECORDED": "reflection",
    "ANNOTATION_CREATED": "note",
    "MEMORY_CORRECTED": "correction",
}


def user_message(batch: Batch) -> str:
    lines = [
        "Notes from several books" if batch.across else f"Book: {_inert(batch.book_title)}",
        "",
    ]
    for ref, page in batch.pages.items():
        new = "yes" if page.changed else "no"
        title = _inert(page.book_title).replace('"', "'")
        book = f' book="{title}"' if batch.across else ""
        lines += [f'<memory id="{ref}" new="{new}"{book}>', f"<note>{_inert(page.text)}</note>"]
        lines += [
            f'<words type="{_TYPE_NAMES[s.event_type]}" day="{s.created_at:%Y-%m-%d}">'
            f"{_inert(s.words)}</words>"
            for s in page.sources
        ]
        lines.append("</memory>")
    lines.append(f"<pairs>{', '.join(' '.join(pair) for pair in batch.pairs)}</pairs>")
    return "\n".join(lines)


def _inert(text: str) -> str:
    """Stop the words of the reader from closing or opening our own tags."""
    text = " ".join(text.split())
    return re.sub(r"<(?=/?(?:memory|note|words)\b)", "(", text, flags=re.IGNORECASE)


_FIELD = re.compile(r"^\W*(SUGGEST|QUOTE|REASON)\W*(M\d{1,3})?\W*:\s*(.*)$")


def parse(raw: str) -> list[Suggestion]:
    """Read the tagged reply. An empty list means that there is nothing to suggest."""
    found: list[Suggestion] = []
    for line in raw.strip().splitlines():
        if re.fullmatch(r"\W*END\W*", line):
            break
        match = _FIELD.match(line)
        if match is None:
            continue
        field, ref, value = match[1], match[2] or "", match[3].strip()
        if field == "SUGGEST":
            if value.strip(" .*").upper() == "NONE":
                continue
            refs = tuple(dict.fromkeys(re.findall(r"\bM\d{1,3}\b", value)))
            kind = re.match(r"\W*([A-Za-z]+)", value)
            found.append(Suggestion(kind[1].lower() if kind else "", refs, (), ""))
        elif not found:
            raise BadLayout("The reply did not follow the required layout.")
        else:
            last = found[-1]
            if field == "QUOTE":
                found[-1] = replace(last, quotes=(*last.quotes, (ref, value)))
            else:
                found[-1] = replace(last, reason=" ".join(value.split()).strip('"“”* '))
    if not found and not re.search(r"^\W*(?:SUGGEST\W+)?NONE\W*$", raw, re.MULTILINE):
        raise BadLayout("The reply did not follow the required layout.")
    return found


def screen(proposals: Sequence[Suggestion], batch: Batch) -> tuple[list[Suggestion], list[str]]:
    """The suggestions that pass, and a reason code for each of the others."""
    kept: list[Suggestion] = []
    rejected: list[str] = []
    for one in proposals:
        try:
            check(one, batch.pages, across=batch.across)
            if any(set(one.refs) == set(other.refs) for other in kept):
                raise Rejected("duplicate")
            if len(kept) >= MAX_SUGGESTIONS:
                raise Rejected("too_many")
            kept.append(one)
        except Rejected as problem:
            rejected.append(problem.reason)
    return kept, rejected


async def only_fair(
    sarvam: SarvamClient,
    log: CallLog,
    batch: Batch,
    kept: Sequence[Suggestion],
    rejected: list[str],
) -> list[Suggestion]:
    """A quote can be real and the reason still wrong. So a second call compares each reason with
    the words behind its memories. Without a clear yes, the suggestion is not saved.

    What notes share must stand in each of them alone. A change is a story of both together."""
    joined = [one for one in kept if one.kind != "conflict"]
    changes = [one for one in kept if one.kind == "conflict"]
    fair: list[Suggestion] = []
    if joined:
        asked = []
        for one in joined:
            pages = [batch.pages[ref] for ref in one.refs]
            notes = [
                (p.book_title or batch.book_title, [s.words for s in p.sources]) for p in pages
            ]
            asked.append(meaning.Joined(one.reason, notes))
        said = await meaning.shared(sarvam, log, asked)
        fair += [one for one, yes in zip(joined, said, strict=True) if yes]
    if changes:
        claims = []
        for one in changes:
            sources = [s for ref in one.refs for s in batch.pages[ref].sources]
            words = [(s.words, "") for s in sorted(sources, key=lambda s: s.created_at)]
            # The check reads "The reader ...", and a reason starts with "The earlier note".
            told = f"Wrote these notes at different times. {one.reason}"
            claims.append(meaning.Claim(told, words))
        verdicts = await meaning.check(sarvam, log, claims)
        fair += [one for one, v in zip(changes, verdicts, strict=True) if v == "fair"]
    rejected += ["unsupported"] * (len(kept) - len(fair))
    return [one for one in kept if one in fair]


def check(one: Suggestion, pages: dict[str, Page], *, across: bool = False) -> None:
    """Everything that can be decided from the suggestion and what the model was shown."""
    # Two books do not contradict each other, and a thought about one is not one about the other.
    if one.kind not in STARTS or (across and one.kind != "repeat"):
        raise Rejected("bad_kind")
    if any(ref not in pages for ref in one.refs):
        raise Rejected("unknown_memory")
    if not 2 <= len(one.refs) <= MAX_TOGETHER:
        raise Rejected("bad_size")
    if not any(pages[ref].changed for ref in one.refs):
        raise Rejected("nothing_new")
    if across and len({pages[ref].book_id for ref in one.refs}) < 2:
        raise Rejected("one_book")
    if one.kind == "conflict":
        pages = _then_and_now(one, pages)
    for ref in one.refs:
        _prove(pages[ref], [quote for name, quote in one.quotes if name == ref])
    if re.search(r"\bM\d{1,3}\b", one.reason):
        raise Rejected("names_an_id")  # The ids of one prompt mean nothing later.
    if not re.match(STARTS[one.kind], one.reason):
        raise Rejected("unclear_kind")
    gate.check_words(one.reason)
    # The rule looks at the start of a sentence: "Both say that the reader is anxious" hides there.
    for part in re.split(r"(?=\bthe reader\b)", one.reason, flags=re.IGNORECASE):
        if gate.judges(part):
            raise Rejected("forbidden_inference")
    gate.check_safe(one.reason)


def _then_and_now(one: Suggestion, pages: dict[str, Page]) -> dict[str, Page]:
    """A change of view has one past and one present, and both were said. Who says A, then B, then A
    again has no older view, and a question is not a view."""
    if len(one.refs) != 2:
        raise Rejected("bad_size")
    said = {
        ref: replace(
            pages[ref],
            sources=[s for s in pages[ref].sources if s.event_type != "QUESTION_ASKED"],
        )
        for ref in one.refs
    }
    if not all(page.sources for page in said.values()):
        raise Rejected("only_asked")
    past, now = sorted(([s.created_at for s in page.sources] for page in said.values()), key=min)
    if max(past) >= min(now):
        raise Rejected("no_order")
    return said


def _prove(page: Page, quotes: list[str]) -> None:
    """One quote really stands in the reader's words behind this memory, and is not an order."""
    code = "quote_not_in_evidence"
    for quote in quotes:
        for source in page.sources:
            if found := gate.find_quote(quote, source.words):
                if not gate.is_order(gate.sentence_with(found, source.words)):
                    return
                code = "instruction"
    raise Rejected(code)


async def _save(
    conn: Connection,
    reader_id: UUID,
    batch: Batch,
    kept: list[Suggestion],
    rejected: list[str],
) -> int | None:
    """Write the suggestions whose memories are all still in use. None: another run took over."""
    await writer.lock(conn, reader_id)
    run = await (
        await conn.execute(
            "select status from memory_reviews where id = %s and reader_id = %s for update",
            (batch.review_id, reader_id),
        )
    ).fetchone()
    if run is None or run["status"] != "running":
        return None
    active = await (
        await conn.execute(
            "select id from memories where reader_id = %s and id = any(%s) and status = 'active'",
            (reader_id, [page.id for page in batch.pages.values()]),
        )
    ).fetchall()
    events = await (
        await conn.execute(
            "select event_id from reader_events where reader_id = %s and event_id = any(%s)",
            (reader_id, [s.event_id for page in batch.pages.values() for s in page.sources]),
        )
    ).fetchall()
    there = {row["id"] for row in active} | {row["event_id"] for row in events}
    known = await (
        await conn.execute(
            "select array_agg(distinct o.memory_id) as ids, s.dismissed_at is not null as dismissed"
            " from memory_suggestions s join memory_suggestion_sources o on o.suggestion_id = s.id"
            " where s.reader_id = %s group by s.id",
            (reader_id,),
        )
    ).fetchall()
    # Not the kind: the model sometimes calls one pair a repeat, and the next time a duplicate.
    before = {frozenset(row["ids"]) for row in known}
    # The reader said that these do not belong together. With a third memory they still do not.
    refused = [frozenset(row["ids"]) for row in known if row["dismissed"]]
    saved = 0
    for one in kept:
        pages = [batch.pages[ref] for ref in one.refs]
        ids = frozenset(page.id for page in pages)
        # The words that the model read are gone too when the reader deleted them in the meantime.
        if not all(p.id in there and all(s.event_id in there for s in p.sources) for p in pages):
            rejected.append("stale_revision")
        elif ids in before:
            rejected.append("duplicate")
        elif any(len(ids & pair) > 1 for pair in refused):
            rejected.append("dismissed")
        elif await _names_unread(conn, reader_id, batch, pages, one.reason):
            rejected.append("unread_name")
        else:
            await _add(conn, reader_id, batch, one, pages)
            saved += 1
    await conn.execute(
        "update memory_reviews set status = 'done', read_ids = %s, suggested = %s, rejected = %s,"
        " finished_at = clock_timestamp() where id = %s",
        (batch.read, saved, len(rejected), batch.review_id),
    )
    return saved


async def _add(
    conn: Connection, reader_id: UUID, batch: Batch, one: Suggestion, pages: list[Page]
) -> None:
    row = await (
        await conn.execute(
            "insert into memory_suggestions (reader_id, review_id, kind, reason)"
            " values (%s, %s, %s, %s) returning id",
            (reader_id, batch.review_id, one.kind, one.reason),
        )
    ).fetchone()
    assert row is not None
    for page in pages:
        for source in page.sources:
            await conn.execute(
                "insert into memory_suggestion_sources"
                " (suggestion_id, memory_id, event_id, reader_id) values (%s, %s, %s, %s)",
                (row["id"], page.id, source.event_id, reader_id),
            )


async def _names_unread(
    conn: Connection, reader_id: UUID, batch: Batch, pages: list[Page], reason: str
) -> bool:
    """A name that one of the books uses only later comes from the model, not from the reader."""
    open_books = await (
        await conn.execute(
            "select book_id, furthest_seq from reading_progress"
            " where reader_id = %s and book_id = any(%s) and completed_at is null",
            (reader_id, list({page.book_id for page in pages})),
        )
    ).fetchall()
    known = " ".join(
        " ".join([page.text, *(s.words for s in page.sources)]) for page in batch.pages.values()
    )
    names = latin_names(reason)
    for book in open_books:
        if await leaked_names(conn, book["book_id"], book["furthest_seq"], names, known):
            return True
    return False
