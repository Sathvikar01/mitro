"""What the Memory page and the end of a session need, on top of the writer and the retrieval."""

from __future__ import annotations

import logging
from uuid import UUID

from serene_reads.ai.answers import enforce_limits
from serene_reads.ai.sarvam import CallLog, SarvamClient
from serene_reads.db import Database
from serene_reads.errors import ApiError
from serene_reads.memory import writer
from serene_reads.memory.dream import Result, consolidate
from serene_reads.memory.recall import embed_texts, list_memories

__all__ = ["catch_up", "correct", "list_memories"]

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
            await enforce_limits(conn, reader_id, sarvam)
        vector = (await embed_texts(sarvam, log, [text]))[0]
    except ApiError:
        vector = None  # A correction always works. Without a vector it is found by its words.
    async with db.writer_tx(reader_id) as conn:
        await log.save(conn, reader_id)
        return await writer.correct(conn, reader_id, memory_id, text, key, vector)
