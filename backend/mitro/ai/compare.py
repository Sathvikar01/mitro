"""The reader compares something in two of their books.

Mitro writes nothing here. For each book it gives the places that share a word with the question,
and apart from them what the reader wrote about it. Each book has its own limit, which removes every
later page before anything is ranked. An ordinary answer never does this: it stays in its own book.
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any
from uuid import UUID

from mitro.ai import retrieval
from mitro.ai.answers import MAX_REQUEST_SECONDS, OWN_WORDS_SECONDS
from mitro.ai.limits import enforce_limits
from mitro.ai.sarvam import HOLD_ANSWER, TRANSLATE_PER_CHARACTER, CallLog, SarvamClient, SarvamError
from mitro.db import Connection, Database
from mitro.errors import ApiError
from mitro.events import without_memory
from mitro.memory import intent, own_words
from mitro.reading.books import get_book

MOST_PLACE = 500  # Characters of one place. A link opens the rest in the book.
MOST_WORDS = 4000  # A note cannot be longer, so the reader's words are always whole.
UNAVAILABLE = "Mitro could not look through your books. Try again."
# Words that ask for the comparison. They say nothing about what is compared.
_FRAME = re.compile(
    r"\b(?:compar\w*|differ\w*|similar\w*|same|both|versus|contrast\w*|books?|stor(?:y|ies)|novels?"
    r"|chapters?|pages?|notes?|not(?:ed|ing)|writ(?:e|es|ing|ten)|wrote|sa(?:y|ys|id)|th(?:ink|ought)"
    r"|read(?:s|ing)?|ask(?:ed)?|mark(?:ed)?|earlier|before)\b",
    re.IGNORECASE,
)


async def compare(
    db: Database,
    sarvam: SarvamClient,
    reader_id: UUID,
    book_id: UUID,
    with_book: UUID,
    question: str,
    up_to_seq: int | None = None,
) -> dict[str, Any]:
    """Both books, the open one first. `words` is None when Mitro may not look at them."""
    if book_id == with_book:
        raise ApiError(422, "same_book", "Choose another book for the comparison.")
    log = CallLog(ends_at=time.monotonic() + MAX_REQUEST_SECONDS)
    with_memory = sarvam.settings.memory_enabled and not without_memory.get()
    async with db.reader_tx(reader_id) as conn:
        books = [await get_book(conn, reader_id, id_) for id_ in (book_id, with_book)]
        translated = 0 if retrieval.is_english(question) else len(question)
        hold = HOLD_ANSWER + translated * TRANSLATE_PER_CHARACTER
        await enforce_limits(conn, reader_id, sarvam, log, hold)
    limits = [book["furthest_seq"] or 0 for book in books]
    chosen = up_to_seq is not None and up_to_seq < limits[0]
    if up_to_seq is not None and chosen:
        limits[0] = up_to_seq
    # In a finished book nothing is a spoiler, until the reader chooses an earlier limit.
    ends = [book["completed_at"] is not None for book in books]
    ends[0] = ends[0] and not chosen
    try:
        query = await retrieval.Asked(sarvam, log, question, "").alone()
        if query.english == question and _needs_english(question):
            raise ApiError(503, "answer_unavailable", UNAVAILABLE)  # "No place" would be false.
        sides = []
        async with db.reader_tx(reader_id) as conn:
            for book, limit, whole in zip(books, limits, ends, strict=True):
                about = _FRAME.sub(" ", query.english)
                places = await retrieval.places(conn, book["id"], limit, about, query.vector)
                saved = []
                if with_memory:
                    saved = await own_words.saved(
                        conn, reader_id, book["id"], query, None, question,
                        None if whole else limit, only_book=True,
                        source_index=sarvam.settings.memory_source_index_enabled,
                    )  # fmt: skip
                sides.append((book, limit, places, saved))
        fitting = await asyncio.gather(
            *(_fitting(sarvam, log, question, query, saved) for *_, saved in sides)
        )
        if any(rows is None for rows in fitting):
            raise ApiError(503, "answer_unavailable", UNAVAILABLE)  # "Nothing" would be false.
    except SarvamError as error:
        raise ApiError(503, "answer_unavailable", UNAVAILABLE) from error
    finally:
        async with db.reader_tx(reader_id) as conn:
            await log.save(conn, reader_id)
    async with db.reader_tx(reader_id) as conn:
        ids = [row["event_id"] for rows in fitting for row in rows or []]
        memories = await _memories(conn, reader_id, ids)
    return {
        "question": question,
        "sides": [
            {
                "book_id": book["id"],
                "book_title": book["title"],
                "up_to_seq": limit,
                "places": [
                    {
                        "passage_id": place.id,
                        "seq": place.seq,
                        "chapter_title": place.chapter_title,
                        "text": own_words.cut(place.content, MOST_PLACE),
                    }
                    for place in places
                ],
                "words": [_entry(row, memories.get(row["event_id"])) for row in rows or []]
                if with_memory
                else None,
            }
            for (book, limit, places, _), rows in zip(sides, fitting, strict=True)
        ],
    }


def _needs_english(question: str) -> bool:
    return any(c.isalpha() for c in question) and not retrieval.is_english(question)


async def _fitting(
    sarvam: SarvamClient,
    log: CallLog,
    question: str,
    query: retrieval.SearchQuery,
    saved: list[dict[str, Any]],
) -> list[dict[str, Any]] | None:
    """The words of the reader in one book that are about the question, oldest first.

    None: the service did not say which ones fit.
    """
    # A wish about the answers says nothing about a book.
    saved = [row for row in saved if row["event_type"] != "PREFERENCE_STATED"]
    if not saved:
        return []
    saved = await own_words.closest(sarvam, log, saved, query, set(), asked=question)
    try:
        async with asyncio.timeout(OWN_WORDS_SECONDS):
            judged = await intent.judge(sarvam, log, question, "", saved, always=True)
    except (SarvamError, TimeoutError):
        return None
    return judged and judged.chosen


async def _memories(conn: Connection, reader_id: UUID, ids: list[UUID]) -> dict[UUID, UUID]:
    """The memory in use that comes from each event, so the reader can change it from here."""
    rows = await (
        await conn.execute(
            "select e.event_id, m.id from unnest(%s::uuid[]) as e (event_id)"
            " join memories m on m.reader_id = %s and m.status = 'active'"
            "  and (m.event_ids @> array[e.event_id] or exists (select 1 from memory_support s"
            "    where s.memory_id = m.id and s.event_id = e.event_id))"
            " order by m.updated_at, m.id",
            (ids, reader_id),
        )
    ).fetchall()
    return {row["event_id"]: row["id"] for row in rows}


def _entry(row: dict[str, Any], memory_id: UUID | None) -> dict[str, Any]:
    """The same names as in the notes next to an answer, so the app shows both in one way."""
    return {
        "memory_id": memory_id,
        "event_id": row["event_id"],
        "kind": "own_words",
        "text": row["words"],
        "note": own_words.say(row["words"], row["event_type"], "en", row["about"], MOST_WORDS),
        "type": row["event_type"],
        "about": row["about"],
        **{name: row[name] for name in ("created_at", "book_id", "book_title", "seq")},
        "chapter_title": row["chapter_title"],
    }
