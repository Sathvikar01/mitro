"""HTTP routes of the companion. docs/companion-api.md describes them."""

from __future__ import annotations

import hmac
import logging
import re
import time
from typing import Annotated, Any, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Header, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from mitro.auth import Reader, need_account
from mitro.companion import (
    briefing,
    connections,
    habits,
    plan,
    recap,
    replies,
    settings,
    telegram,
)
from mitro.companion.pause import MAX_DAYS
from mitro.errors import ApiError
from mitro.events import NO_NUL, IdempotencyKey
from mitro.languages import Language
from mitro.memory.schedule import dream_for_absent

router = APIRouter(prefix="/api/v1")
logger = logging.getLogger(__name__)
TICK_SECONDS = 120  # Of one call from the schedule. A function on Vercel may run longer than that.


class ReplyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=2, max_length=2000, pattern=NO_NUL),
    ]
    book_id: UUID
    input_mode: Literal["text", "voice"] = "text"
    transcript_event_id: UUID | None = None
    idempotency_key: IdempotencyKey


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    push_enabled: bool | None = None
    brief_at: Annotated[str, StringConstraints(pattern=r"^[0-9]{2}:[0-9]{2}$")] | None = None
    timezone: Annotated[str, StringConstraints(max_length=60)] | None = None
    daily_minutes: int | None = Field(default=None, ge=5, le=180)
    words_per_minute: int | None = Field(default=None, ge=60, le=400)
    yearly_books: int | None = Field(default=None, ge=0, le=366)  # 0 is no goal.
    answer_language: Language | None = None
    dreams_enabled: bool | None = None  # Off: no reading of the words while the reader is away.
    pause_days: int | None = Field(default=None, ge=0, le=MAX_DAYS)  # 0 ends the pause.


class BriefingWish(BaseModel):
    model_config = ConfigDict(extra="forbid")

    book_id: UUID | None = None
    story: bool = False


class RecapWish(BaseModel):
    model_config = ConfigDict(extra="forbid")

    book_id: UUID | None = None


class BriefingHide(BaseModel):
    model_config = ConfigDict(extra="forbid")

    book_id: UUID
    hidden: bool


@router.get("/companion/today")
async def today(request: Request, reader: Reader, book_id: UUID | None = None) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        prefs = await settings.get_settings(conn, reader)
        day = await briefing.get_day(conn, reader, book_id)
        return {
            "book": {"id": day.book["id"], "title": day.book["title"]} if day else None,
            "briefing": await briefing.find_briefing(conn, day) if day else None,
            "hidden": await briefing.is_hidden(conn, day) if day else False,
            "plan": await plan.get_plan(conn, reader, day.book["id"], day.date) if day else None,
            "week": await settings.week(conn, reader, prefs["timezone"]),
            "connections": await connections.list_connections(conn, reader, 1),
        }


@router.get("/companion/habits")
async def read_habits(request: Request, reader: Reader) -> dict[str, Any]:
    """Streak, freezes, the goals of the day and the year, and milestones."""
    async with request.app.state.db.reader_tx(reader) as conn:
        return await habits.habits(conn, reader)


@router.post("/companion/briefing")
async def make_briefing(
    request: Request, reader: Reader, body: BriefingWish | None = None
) -> dict[str, Any]:
    state, wish = request.app.state, body or BriefingWish()
    return await briefing.make_briefing(
        state.db, state.sarvam, reader, wish.book_id, story=wish.story
    )


@router.put("/companion/briefing/hidden", status_code=204)
async def hide_briefing(request: Request, reader: Reader, body: BriefingHide) -> None:
    async with request.app.state.db.reader_tx(reader) as conn:
        await briefing.hide_briefing(conn, reader, body.book_id, body.hidden)


@router.post("/companion/briefings/{briefing_id}/audio")
async def speak_briefing(request: Request, reader: Reader, briefing_id: UUID) -> Response:
    state = request.app.state
    audio = await briefing.speak_briefing(state.db, state.sarvam, reader, briefing_id)
    return Response(audio, media_type="audio/mpeg", headers={"cache-control": "private, no-store"})


@router.post("/companion/recap")
async def make_recap(
    request: Request, reader: Reader, body: RecapWish | None = None
) -> dict[str, Any]:
    state, wish = request.app.state, body or RecapWish()
    return await recap.make_recap(state.db, state.sarvam, reader, wish.book_id)


@router.post("/companion/replies")
async def send_reply(request: Request, reader: Reader, body: ReplyBody) -> dict[str, Any]:
    state = request.app.state
    return await replies.reply(
        state.db,
        state.sarvam,
        reader,
        body.book_id,
        text=body.text,
        input_mode=body.input_mode,
        transcript_event_id=body.transcript_event_id,
        key=body.idempotency_key,
    )


async def _settings(request: Request, reader: UUID) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        found = await settings.get_settings(conn, reader)
    linked = found.pop("linked")
    return {
        **found,
        "telegram": {"available": request.app.state.telegram.available, "linked": linked},
    }


@router.get("/companion/settings")
async def read_settings(request: Request, reader: Reader) -> dict[str, Any]:
    return await _settings(request, reader)


@router.patch("/companion/settings")
async def update_settings(request: Request, reader: Reader, body: SettingsUpdate) -> dict[str, Any]:
    changes = body.model_dump(exclude_none=True)
    if "brief_at" in changes and not "05:00" <= changes["brief_at"] <= "22:00":
        raise ApiError(422, "bad_time", "Choose a time from 05:00 to 22:00.")
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", changes.get("brief_at", "08:00")):
        raise ApiError(422, "bad_time", "This is not a time of the day.")
    async with request.app.state.db.reader_tx(reader) as conn:
        # The zone first: it decides which day is today.
        days = changes.pop("pause_days", None)
        await settings.update_settings(conn, reader, changes)
        if days is not None:
            await settings.pause(conn, reader, days)
    return await _settings(request, reader)


@router.post("/companion/telegram/link")
async def link_telegram(request: Request, reader: Reader) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        await need_account(conn, "Create a free account to get messages in Telegram.")
        return await telegram.make_code(conn, request.app.state.telegram, reader)


@router.delete("/companion/telegram", status_code=204)
async def unlink_telegram(request: Request, reader: Reader) -> None:
    async with request.app.state.db.reader_tx(reader) as conn:
        await telegram.unlink(conn, reader)


@router.get("/connections")
async def list_connections(request: Request, reader: Reader) -> list[dict[str, Any]]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await connections.list_connections(conn, reader)


@router.post("/connections/refresh")
async def refresh_connections(request: Request, reader: Reader) -> dict[str, str]:
    state = request.app.state
    return {"outcome": await connections.refresh(state.db, state.sarvam, reader)}


@router.post("/connections/{connection_id}/dismissal", status_code=204)
async def dismiss_connection(request: Request, reader: Reader, connection_id: UUID) -> None:
    async with request.app.state.db.reader_tx(reader) as conn:
        await connections.dismiss(conn, reader, connection_id)


@router.post("/companion/tick")
async def tick(
    request: Request, authorization: Annotated[str | None, Header()] = None
) -> dict[str, int]:
    state = request.app.state
    secret = state.settings.cron_secret.get_secret_value()
    if not secret or not hmac.compare_digest(
        (authorization or "").encode(), f"Bearer {secret}".encode()
    ):
        raise ApiError(401, "not_allowed", "Only the schedule may call this.")
    # Guests who did nothing for 30 days. A problem here must not stop the messages.
    try:
        async with state.db.service_tx() as conn:
            await conn.execute("select app.delete_old_guests(20)")
    except psycopg.Error as error:
        logger.error("old guests were not deleted: %s", type(error).__name__)
    end = time.monotonic() + TICK_SECONDS
    counts = await telegram.tick(state.db, state.sarvam, state.telegram)
    # A message has its hour, and a dream can wait for the next call.
    dreams = await dream_for_absent(state.db, state.sarvam, end - time.monotonic())
    return {**counts, "dreams": dreams}


@router.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: Annotated[str | None, Header()] = None,
) -> dict[str, bool]:
    state = request.app.state
    if not state.telegram.is_from_telegram(x_telegram_bot_api_secret_token):
        raise ApiError(401, "not_allowed", "Only Telegram may call this.")
    if int(request.headers.get("content-length") or 0) > 100_000:
        raise ApiError(413, "too_large", "This update is too large.")
    update = await request.json()
    if isinstance(update, dict):
        await telegram.receive(state.db, state.sarvam, state.telegram, update)
    return {"ok": True}
