"""What the Memory page and the end of a session need, on top of the writer and the retrieval."""

from __future__ import annotations

import logging
from uuid import UUID

from mitro.ai.limits import enforce_limits
from mitro.ai.sarvam import HOLD_ONE_VECTOR, CallLog, SarvamClient
from mitro.db import Database
from mitro.errors import ApiError
from mitro.memory import writer
from mitro.memory.dream import Result, consolidate
from mitro.memory.recall import (
    Part,
    books_with_pages,
    embed_texts,
    list_memories,
    one_memory,
    versions_of,
)
from mitro.memory.review import review

__all__ = [
    "Part",
    "books_with_pages",
    "catch_up",
    "correct",
    "dream",
    "keep",
    "list_memories",
    "look_back",
    "one_memory",
    "versions_of",
]

logger = logging.getLogger(__name__)

MAX_KEPT = 600  # The database allows no longer memory.
MAX_REVIEWS = 3  # Of single books, in one look back. The next one continues.


async def catch_up(db: Database, sarvam: SarvamClient, reader_id: UUID) -> Result:
    """Consolidate, and never let a problem in it break the request of the reader."""
    try:
        return await consolidate(db, sarvam, reader_id)
    except Exception as error:
        # The type only: a database error can repeat the words of the reader.
        logger.error("memory run stopped: %s", type(error).__name__)
        return Result("failed")


async def look_back(db: Database, sarvam: SarvamClient, reader_id: UUID) -> None:
    """Review the memories of earlier sessions: each book first, and then once across the books. It
    runs after the reply or from the schedule, so nobody waits for it."""
    try:
        for _ in range(MAX_REVIEWS):
            outcome = await review(db, sarvam, reader_id)
            if outcome != "done":
                break
        if outcome in ("done", "idle"):
            await review(db, sarvam, reader_id, across=True)
    except Exception as error:
        logger.error("memory review stopped: %s", type(error).__name__)


async def dream(db: Database, sarvam: SarvamClient, reader_id: UUID) -> None:
    """All that memory does by itself: read the new words, then compare what they became."""
    result = await catch_up(db, sarvam, reader_id)
    if result.outcome in ("done", "idle"):  # While words still wait, a look back is too early.
        await look_back(db, sarvam, reader_id)


async def correct(
    db: Database, sarvam: SarvamClient, reader_id: UUID, memory_id: UUID, text: str, key: str
) -> UUID:
    text = " ".join(text.split())
    vector = await _vector(db, sarvam, reader_id, text)
    async with db.writer_tx(reader_id) as conn:
        return await writer.correct(conn, reader_id, memory_id, text, key, vector)


async def keep(
    db: Database,
    sarvam: SarvamClient,
    reader_id: UUID,
    *,
    event_id: UUID | None,
    highlight_id: UUID | None,
    text: str | None,
) -> UUID:
    """Save the words of a note or a reflection as a memory of its book, just as they are."""
    async with db.reader_tx(reader_id) as conn:
        source = await writer.find_words(conn, reader_id, event_id, highlight_id)
    words = " ".join(source["words"].split())
    # A long note does not fit. Then the reader chooses a part, and adds no other words.
    part = " ".join((text or words).split())
    if part not in words:
        raise ApiError(422, "other_words", "Choose words that stand in your note.")
    if not 3 <= len(part) <= MAX_KEPT:
        raise ApiError(
            422, "too_long", f"Choose a part of your note, with 3 to {MAX_KEPT} characters."
        )
    writer.refuse_orders(part)
    vector = await _vector(db, sarvam, reader_id, part)
    async with db.writer_tx(reader_id) as conn:
        # The reader can change or delete the note while the vector is made.
        source = await writer.find_words(conn, reader_id, event_id, highlight_id)
        if part not in " ".join(source["words"].split()):
            raise ApiError(409, "note_changed", "This note changed a moment ago. Look at it again.")
        return await writer.keep(conn, reader_id, source, part, vector)


async def _vector(db: Database, sarvam: SarvamClient, reader_id: UUID, text: str) -> str | None:
    """The words of the reader are saved in every case. Without a vector, their words find them."""
    log = CallLog()
    try:
        async with db.reader_tx(reader_id) as conn:
            await enforce_limits(conn, reader_id, sarvam, log, HOLD_ONE_VECTOR)
        vector = (await embed_texts(sarvam, log, [text]))[0]
    except ApiError:
        vector = None
    # On its own: the call is paid, also when the change is refused.
    async with db.reader_tx(reader_id) as conn:
        await log.save(conn, reader_id)
    return vector
