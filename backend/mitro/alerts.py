"""What is wrong with the live app now. `.github/workflows/alerts.yml` tells the owner."""

from __future__ import annotations

import asyncio
import logging

import psycopg

from mitro.db import Database

logger = logging.getLogger(__name__)

RECORD_SECONDS = 3
# Sarvam fails now and then, and a second attempt helps. Fewer failures than this are no problem.
MIN_FAILED_CALLS = 3
NEARLY_SPENT = 0.9
NO_CREDIT = frozenset(("insufficient_quota_error", "http_402"))


async def record_server_error(db: Database, route: str, error: Exception) -> None:
    """Never raises: the reader must get their answer also when the database is the problem."""
    try:
        async with asyncio.timeout(RECORD_SECONDS), db.service_tx() as conn:
            await conn.execute(
                "select app.record_server_error(%s, %s)", (route, type(error).__name__)
            )
    except (psycopg.Error, TimeoutError) as problem:
        logger.error("a server error was not recorded: %s", type(problem).__name__)


async def live_problems(db: Database, daily_spend_limit_inr: float) -> list[str]:
    """Codes only. The list is public, so it has no route, no count and nothing about a reader."""
    async with db.service_tx() as conn:
        row = await (await conn.execute("select * from app.live_problems()")).fetchone()
    assert row is not None
    found = {
        "server_errors": row["server_errors"] > 0,
        "ai_no_credit": row["last_code"] in NO_CREDIT,
        "ai_failing": row["ai_failed"] >= MIN_FAILED_CALLS
        and row["ai_failed"] * 2 >= row["ai_calls"],
        "ai_daily_limit_near": float(row["spent_inr"]) >= daily_spend_limit_inr * NEARLY_SPENT,
    }
    return [code for code, wrong in found.items() if wrong]
