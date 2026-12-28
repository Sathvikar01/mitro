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
from mitro.memory.recall import Part, books_with_pages, embed_texts, list_memories, one_memory

__all__ = ["Part", "books_with_pages", "catch_up", "correct", "list_memories", "one_memory"]

logger = logging.getLogger(__name__)


async def catch_up(db: Database, sarvam: SarvamClient, reader_id: UUID) -> Result:
    """Consolidate, and never let a problem in it break the request of the reader."""
    try:
        return await consolidate(db, sarvam, reader_id)
    except Exception as error:
        # The type only: a database error can repeat the words of the reader.
        logger.error("memory run stopped: %s", type(error).__name__)
        return Result("failed")


async def correct(
    db: Database, sarvam: SarvamClient, reader_id: UUID, memory_id: UUID, text: str, key: str
) -> UUID:
    text = " ".join(text.split())
    log = CallLog()
    try:
        async with db.reader_tx(reader_id) as conn:
            await enforce_limits(conn, reader_id, sarvam, log, HOLD_ONE_VECTOR)
        vector = (await embed_texts(sarvam, log, [text]))[0]
    except ApiError:
        vector = None  # A correction always works. Without a vector it is found by its words.
    # On its own: the call is paid, also when the correction is refused.
    async with db.reader_tx(reader_id) as conn:
        await log.save(conn, reader_id)
    async with db.writer_tx(reader_id) as conn:
        return await writer.correct(conn, reader_id, memory_id, text, key, vector)
