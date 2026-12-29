"""The story so far: one short text for each part of the book that the reader has read.

A part is a chapter, or a piece of a long one. Its text is written once, from the passages of that
part alone, and then kept. So a book costs each part once, and nothing after the furthest page of
the reader can get in: the model never receives it.
"""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb

from mitro.ai import claims
from mitro.ai.limits import enforce_limits
from mitro.ai.prompts import RECAP_PROMPT, recap_system_prompt
from mitro.ai.retrieval import Passage
from mitro.ai.sarvam import (
    CHAT_INPUT_PER_TOKEN,
    CHAT_OUTPUT_PER_TOKEN,
    MIN_SECONDS,
    CallLog,
    SarvamClient,
    SarvamError,
)
from mitro.ai.validation import InvalidAnswer, check_prose, find_citations
from mitro.companion.assembly import sentences, spoken_title
from mitro.companion.briefing import (
    CLAIM_SECONDS,
    MAX_TRIES,
    MIN_SCENE_WORDS,
    check_retelling,
    names_in,
    passages_message,
    refuse_unread_names,
    sections_of,
)
from mitro.companion.settings import get_settings, open_book
from mitro.db import Connection, Database
from mitro.errors import ApiError
from mitro.languages import texts
from mitro.reading.books import get_book

PART_CHARS = 24_000  # About 6,000 tokens. A longer chapter is told in pieces, and never cut.
PART_PASSAGES = 99  # The refs in a reply go from P1 to P99.
NEW_PARTS = 8  # For one request. The rest waits for the next one.
PARALLEL = 4  # Sarvam allows about 60 calls a minute for the whole project.
REQUEST_SECONDS = 50  # Telegram and the browser wait for the reply.
MAX_CHARS, MAX_OUTPUT_TOKENS = 700, 700
MAX_SENTENCES = 5  # The prompt asks for three.

_TITLE = texts("recap.title")
_MORE = texts("recap.more")
_BY_AI = texts("recap.by_ai")


@dataclass(slots=True)
class Part:
    chapter: int
    title: str
    first: int
    last: int
    count: int
    chars: int
    words: int


@dataclass(frozen=True, slots=True)
class _Work:
    """What a recap is for. The place is the last passage of a part."""

    reader: UUID
    book: UUID
    language: str

    def key(self, part: Part) -> tuple[Any, ...]:
        return self.reader, self.book, part.last, self.language, RECAP_PROMPT


_KEY = "reader_id = %s and book_id = %s and last_seq = %s and language = %s and prompt_version = %s"


async def make_recap(
    db: Database,
    sarvam: SarvamClient,
    reader_id: UUID,
    book_id: UUID | None = None,
    language: str | None = None,
) -> dict[str, Any]:
    """The kept texts in the order of the book. At most `NEW_PARTS` new ones are written first,
    the newest chapters before the old ones, because they help most to go on."""
    ends_at = time.monotonic() + REQUEST_SECONDS
    async with db.reader_tx(reader_id) as conn:
        language = language or (await get_settings(conn, reader_id))["answer_language"]
        if book_id is None:
            last = await open_book(conn, reader_id)
            book_id = last["id"] if last else None
        book = await get_book(conn, reader_id, book_id) if book_id else None
        parts = await _parts(conn, book["id"], book["furthest_seq"] or 0) if book else []
        if book is None or not parts:
            raise ApiError(
                409, "nothing_to_retell", "Read a few pages first. Then there is a story to tell."
            )
        work = _Work(reader_id, book["id"], language)
        saved = await _saved(conn, work)
    open_parts = [p for p in parts if saved.get(p.last, "open") == "open"]
    claims, refusal = await _claim(db, sarvam, work, open_parts[::-1][:NEW_PARTS], ends_at)
    if claims:
        gate = asyncio.Semaphore(PARALLEL)
        results = await asyncio.gather(
            *(_write_part(db, sarvam, work, gate, *claim) for claim in claims),
            return_exceptions=True,
        )
        for result in results:
            if isinstance(result, BaseException):
                raise result
        async with db.reader_tx(reader_id) as conn:
            saved = await _saved(conn, work)
            # The open chapter of an earlier request ended at an earlier page.
            await conn.execute(
                "delete from chapter_recaps where reader_id = %s and book_id = %s"
                " and language = %s and prompt_version = %s and state <> 'writing'"
                " and last_seq <> all(%s)",
                (reader_id, work.book, language, RECAP_PROMPT, [p.last for p in parts]),
            )
    chapters = _chapters(parts, saved)
    if not chapters:
        raise refusal or ApiError(
            503, "recap_unavailable", "The story could not be written now. Try again in a minute."
        )
    return {
        "book_id": book["id"],
        "book_title": book["title"],
        "language": language,
        "chapters": chapters,
        "more": any(saved.get(p.last, "open") in ("open", "busy") for p in parts),
    }


def recap_text(recap: dict[str, Any]) -> str:
    """The same as plain text, for a chat."""
    language = recap["language"]
    told = [f"{c['chapter']}. {spoken_title(c['title'])}\n{c['text']}" for c in recap["chapters"]]
    end = [_MORE[language]] if recap["more"] else []
    title = _TITLE[language].format(title=recap["book_title"])
    return "\n\n".join([title, *told, *end, _BY_AI[language]])


async def _parts(conn: Connection, book_id: UUID, limit: int) -> list[Part]:
    """The read part of the book, in pieces. Reading on changes only the last, open piece."""
    rows = await (
        await conn.execute(
            "select p.seq, char_length(p.content) as chars, c.ordinal, c.title,"
            " array_length(regexp_split_to_array(trim(p.content), '\\s+'), 1) as words"
            " from passages p join chapters c on c.id = p.chapter_id"
            " where p.book_id = %s and p.seq <= %s and p.kind in ('text', 'verse') order by p.seq",
            (book_id, limit),
        )
    ).fetchall()
    parts: list[Part] = []
    for row in rows:
        now = parts[-1] if parts else None
        if (
            now is None
            or now.chapter != row["ordinal"]
            or now.chars + row["chars"] > PART_CHARS
            or now.count == PART_PASSAGES
        ):
            now = Part(row["ordinal"], row["title"], row["seq"], row["seq"], 0, 0, 0)
            parts.append(now)
        now.last = row["seq"]
        now.count += 1
        now.chars += row["chars"]
        now.words += row["words"]
    return [p for p in parts if p.words >= MIN_SCENE_WORDS]


async def _saved(conn: Connection, work: _Work) -> dict[int, dict[str, Any] | str]:
    """For each known part: its content, or "busy", "tired" (no more tries today) or "open"."""
    rows = await (
        await conn.execute(
            "select last_seq, content, case"
            " when state = 'writing' and claimed_at > now() - make_interval(secs => %s) then 'busy'"
            " when state = 'failed' and attempts >= %s and claimed_at > now() - interval '1 day'"
            "  then 'tired' else 'open' end as state"
            " from chapter_recaps where reader_id = %s and book_id = %s and language = %s"
            " and prompt_version = %s",
            (CLAIM_SECONDS, MAX_TRIES, work.reader, work.book, work.language, RECAP_PROMPT),
        )
    ).fetchall()
    return {row["last_seq"]: row["content"] or row["state"] for row in rows}


def _chapters(parts: list[Part], saved: dict[int, dict[str, Any] | str]) -> list[dict[str, Any]]:
    chapters: list[dict[str, Any]] = []
    for part in parts:
        content = saved.get(part.last)
        if not isinstance(content, dict):
            continue
        if not chapters or chapters[-1]["chapter"] != part.chapter:
            empty = {"chapter": part.chapter, "title": part.title, "text": "", "quotes": []}
            chapters.append(empty)
        chapter = chapters[-1]
        chapter["text"] = f"{chapter['text']} {content['text']}".strip()
        chapter["quotes"] += content["quotes"]
    return chapters


_Claim = tuple[Part, datetime, CallLog]


async def _claim(
    db: Database, sarvam: SarvamClient, work: _Work, parts: list[Part], ends_at: float
) -> tuple[list[_Claim], ApiError | None]:
    """Each part gets a row and a hold on its money in one transaction. A limit ends the list, and
    the reader still gets what is there."""
    claims: list[_Claim] = []
    for part in parts:
        log = CallLog(ends_at=ends_at)
        # Two tries and their two checks, with about three characters for a token. The real cost is
        # about a third.
        tokens_in, tokens_out = part.chars / 3 + 1200, MAX_OUTPUT_TOKENS
        hold = 4 * (tokens_in * CHAT_INPUT_PER_TOKEN + tokens_out * CHAT_OUTPUT_PER_TOKEN)
        try:
            async with db.reader_tx(work.reader) as conn:
                row = await (
                    await conn.execute(
                        "insert into chapter_recaps as r (reader_id, book_id, last_seq, language,"
                        " prompt_version, first_seq, claimed_at)"
                        " values (%s, %s, %s, %s, %s, %s, clock_timestamp())"
                        " on conflict (reader_id, book_id, last_seq, language, prompt_version)"
                        " do update set state = 'writing', claimed_at = excluded.claimed_at,"
                        "  attempts = case when r.claimed_at > now() - interval '1 day'"
                        "   then r.attempts + 1 else 1 end"
                        " where r.state = 'failed' or (r.state = 'writing'"
                        "  and r.claimed_at <= now() - make_interval(secs => %s))"
                        " returning claimed_at",
                        (*work.key(part), part.first, CLAIM_SECONDS),
                    )
                ).fetchone()
                if row is None:
                    continue  # Another request writes it now.
                await enforce_limits(conn, work.reader, sarvam, log, hold)
        except ApiError as error:
            return claims, error
        claims.append((part, row["claimed_at"], log))
    return claims, None


async def _write_part(
    db: Database,
    sarvam: SarvamClient,
    work: _Work,
    gate: asyncio.Semaphore,
    part: Part,
    claimed_at: datetime,
    log: CallLog,
) -> None:
    content: dict[str, Any] | None = None
    try:
        async with gate:
            content = await _write(db, sarvam, log, work, part)
    finally:
        async with db.reader_tx(work.reader) as conn:
            # A part that the end of the request stopped, before or in its turn, is no failed try.
            tried = bool(log.rows) and log.seconds_left() >= MIN_SECONDS
            await log.save(conn, work.reader)
            mine = (*work.key(part), claimed_at)
            if content or tried:
                await conn.execute(
                    f"update chapter_recaps set state = %s, content = %s where {_KEY}"
                    " and state = 'writing' and claimed_at = %s",
                    (
                        "ready" if content else "failed",
                        Jsonb(content) if content else None,
                        *mine,
                    ),
                )
            else:
                await conn.execute(
                    f"delete from chapter_recaps where {_KEY} and state = 'writing'"
                    " and claimed_at = %s",
                    mine,
                )


async def _write(
    db: Database, sarvam: SarvamClient, log: CallLog, work: _Work, part: Part
) -> dict[str, Any] | None:
    async with db.reader_tx(work.reader) as conn:
        rows = await (
            await conn.execute(
                "select id, seq, content, kind from passages where book_id = %s"
                " and seq between %s and %s and kind in ('text', 'verse') order by seq",
                (work.book, part.first, part.last),
            )
        ).fetchall()
    passages = [Passage(r["id"], r["seq"], r["content"], r["kind"], part.title) for r in rows]
    system = recap_system_prompt(work.language)
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": passages_message(passages)},
    ]
    for _ in range(2):
        try:
            raw = await sarvam.chat(
                messages, log, prompt_version=RECAP_PROMPT, max_tokens=MAX_OUTPUT_TOKENS
            )
        except SarvamError:
            return None
        row = log.rows[-1]
        try:
            text, names, content = check_recap(raw, passages, work.language)
            await refuse_unread_names(
                db, work.reader, work.book, part.last, work.language, passages, [text], names
            )
            sources = [p.content for p in passages]
            await claims.refuse_unproven(sarvam, log, "", text, sources)
            return content
        except SarvamError:
            return None  # Without its check, the part is not shown.
        except InvalidAnswer as problem:
            row.update(status="invalid_output", error_code="invalid_recap")
            messages += [
                {"role": "assistant", "content": raw[:2500] or "(empty)"},
                {
                    "role": "user",
                    "content": f"{problem} Write the full reply again in the required layout.",
                },
            ]
    return None


_HEADING = re.compile(r"^\s*(SUMMARY|CITATIONS|NAMES):\s*(.*)$")


def check_recap(
    raw: str, passages: list[Passage], language: str
) -> tuple[str, list[str], dict[str, Any]]:
    """The text, the names in it, and what is saved. The same rules as for the scene of a
    briefing: exact quotations, the right script, nobody speaks as "I"."""
    sections = sections_of(raw, _HEADING)
    if not {"SUMMARY", "CITATIONS"} <= sections.keys():
        raise InvalidAnswer("The reply did not follow the required layout.")
    names = names_in(sections)
    # First the length, with the number: the model shortens its text only when it knows by how much.
    if (count := len(sentences(sections["SUMMARY"]))) > MAX_SENTENCES:
        raise InvalidAnswer(
            f"SUMMARY has {count} sentences. Keep the first event, the most important one and the"
            " last one. Write exactly three short sentences, and one citation for each."
        )
    text = check_prose(sections["SUMMARY"], language, MAX_CHARS, names)
    by_ref = {f"P{i}": p for i, p in enumerate(passages, start=1)}
    found = find_citations(sections["CITATIONS"], {ref: p.content for ref, p in by_ref.items()})
    if not found:
        raise InvalidAnswer(
            "No citation matched. Copy each quote exactly, word for word, from the named passage."
        )
    check_retelling(text, names)
    quotes = [{"seq": by_ref[q.ref].seq, "quote": q.quote} for q in found]
    return text, names, {"text": text, "quotes": quotes}
