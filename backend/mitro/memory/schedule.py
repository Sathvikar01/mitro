"""Dream for readers who left. The schedule calls it, and no reader waits for it.

The database chooses who: no reading for 20 minutes, new words or memories, not turned off by the
reader, and one turn in six hours. So two calls at the same time never take the same reader.
"""

from __future__ import annotations

import asyncio
import logging
from uuid import UUID

from mitro.ai.sarvam import SarvamClient
from mitro.db import Database
from mitro.memory import center
from mitro.reading import progress

logger = logging.getLogger(__name__)

MAX_READERS = 5  # In one call. The next one is 15 minutes later.
MIN_SECONDS = 40  # With less time left, a dream would be cut off, and its turn would be lost.


async def dream_for_absent(db: Database, sarvam: SarvamClient, seconds: float) -> int:
    """Take one reader after the other while there is time. Returns how many dreams ended."""
    if not sarvam.settings.memory_enabled:
        return 0
    clock = asyncio.get_running_loop()
    end = clock.time() + seconds
    dreams = 0
    for _ in range(MAX_READERS):
        left = end - clock.time()
        if left < MIN_SECONDS:
            break
        # One at a time: a reader who was taken and not reached would wait six hours.
        async with db.service_tx() as conn:
            row = await (await conn.execute("select reader from app.claim_dreams(1)")).fetchone()
        if row is None:
            break
        try:
            async with asyncio.timeout(left):
                await _close_sessions(db, row["reader"])
                await center.dream(db, sarvam, row["reader"])
            dreams += 1
        except TimeoutError:
            logger.warning("a dream was cut off")
        except Exception as error:
            # The type only: a database error can repeat the words of the reader.
            logger.error("a dream stopped: %s", type(error).__name__)
    return dreams


async def _close_sessions(db: Database, reader_id: UUID) -> None:
    """A page that was closed badly leaves its session open, and open sessions are not read."""
    async with db.reader_tx(reader_id) as conn:
        left = await (
            await conn.execute(
                # The reader can come back in this second. Then the session is theirs again.
                "select id from reading_sessions where reader_id = %s and ended_at is null"
                " and last_activity_at < now() - interval '20 minutes' for update",
                (reader_id,),
            )
        ).fetchall()
        for row in left:
            await progress.end_session(conn, reader_id, row["id"], reason="inactive")
