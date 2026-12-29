"""The limits for paid calls. They protect the one Sarvam balance that all readers share."""

from __future__ import annotations

from uuid import UUID

from mitro.ai.sarvam import CallLog, SarvamClient
from mitro.db import Connection
from mitro.errors import ApiError


async def enforce_limits(
    conn: Connection, reader_id: UUID, sarvam: SarvamClient, log: CallLog, hold: float
) -> None:
    """Hold what the request may cost, or refuse it. `log.save` puts the real cost in its place.

    It takes one lock for all readers until the commit. Call it late in a short transaction."""
    limits = sarvam.settings
    held = await (
        await conn.execute(
            "select * from app.hold_payment(%s, %s::numeric, %s::numeric, %s, %s::numeric)",
            (
                log.request_id,
                hold,
                limits.daily_spend_limit_inr,
                limits.demo_reader_id,
                limits.demo_reserve_inr,
            ),
        )
    ).fetchone()
    row = await (
        await conn.execute(
            "select count(*) filter (where created_at > now() - interval '1 minute') as minute,"
            " count(*) as day, app.guest_spending() as guests from model_calls"
            " where reader_id = %s and created_at > now() - interval '1 day'",
            (reader_id,),
        )
    ).fetchone()
    assert held is not None and row is not None
    if max(row["minute"] + 1, held["recent"]) > limits.minute_call_limit:
        raise ApiError(429, "too_fast", "Too many questions in one minute. Wait a moment.")
    if not held["allowed"]:
        raise ApiError(429, "daily_limit", "Answers and audio are used up for today. Keep reading.")
    if row["guests"] is not None and (  # None: a reader with an account.
        row["day"] + held["unfinished"] >= limits.guest_daily_call_limit
        or row["guests"] > limits.guest_daily_spend_limit_inr
    ):
        raise ApiError(
            429,
            "guest_limit",
            "Create a free account to ask more questions. Your place and notes stay.",
        )
    if row["day"] + held["unfinished"] >= limits.daily_call_limit:
        raise ApiError(429, "daily_limit", "You reached today's limit for answers and audio.")
