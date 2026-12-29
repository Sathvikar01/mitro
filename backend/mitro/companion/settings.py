"""How and when the companion may speak to a reader."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from mitro.db import Connection
from mitro.errors import ApiError


async def get_settings(conn: Connection, reader_id: UUID) -> dict[str, Any]:
    row = await (
        await conn.execute(
            "select coalesce(s.push_enabled, false) as push_enabled,"
            " to_char(coalesce(s.brief_at, '08:00'::time), 'HH24:MI') as brief_at,"
            " coalesce(s.timezone, 'Asia/Kolkata') as timezone,"
            " coalesce(s.daily_minutes, 15) as daily_minutes,"
            " coalesce(s.words_per_minute, 180) as words_per_minute, p.answer_language,"
            " coalesce(s.dreams_enabled, true) as dreams_enabled,"
            " coalesce(s.yearly_books, 0) as yearly_books,"
            # The first day on which a message may come again. A pause that is over is no pause.
            " case when s.paused_until > (now() at time zone s.timezone)::date"
            "  then s.paused_until end as paused_until,"
            " exists (select 1 from telegram_links l where l.reader_id = p.id) as linked"
            " from profiles p left join companion_settings s on s.reader_id = p.id where p.id = %s",
            (reader_id,),
        )
    ).fetchone()
    if row is None:
        raise ApiError(403, "no_profile", "This account has no reader profile.")
    return row


async def update_settings(conn: Connection, reader_id: UUID, changes: dict[str, Any]) -> None:
    language = changes.pop("answer_language", None)
    if language:
        await conn.execute(
            "update profiles set answer_language = %s, updated_at = now() where id = %s",
            (language, reader_id),
        )
    if "timezone" in changes:
        name = zone(changes["timezone"]).key
        # The database computes with the zone too, and its list can be older than that of Python.
        found = await conn.execute("select 1 from pg_timezone_names where name = %s", (name,))
        if await found.fetchone() is None:
            raise ApiError(422, "bad_timezone", "This time zone is not known.")
    if not changes:
        return
    # The names come from the fields of a closed Pydantic model, never from the request.
    names = list(changes)
    new_time = "daily_minutes" in changes or "words_per_minute" in changes
    if new_time:
        await lock_briefings(conn, reader_id)
    await conn.execute(
        f"insert into companion_settings (reader_id, {', '.join(names)})"
        f" values (%s, {', '.join(['%s'] * len(names))}) on conflict (reader_id) do update set"
        f" {', '.join(f'{n} = excluded.{n}' for n in names)}, updated_at = now()",
        [reader_id, *changes.values()],
    )
    if new_time:
        # Today's briefing counts with the old time or pace. A new one costs nothing.
        day = local_day((await get_settings(conn, reader_id))["timezone"])
        await conn.execute(
            "update briefings set stale = true where reader_id = %s and local_date = %s",
            (reader_id, day),
        )


async def pause(conn: Connection, reader_id: UUID, days: int) -> None:
    """No scheduled message for some days, and today is the first of them. 0 ends the pause."""
    today = local_day((await get_settings(conn, reader_id))["timezone"])
    until = today + timedelta(days=days) if days else None
    await update_settings(conn, reader_id, {"paused_until": until})


async def lock_briefings(conn: Connection, reader_id: UUID) -> None:
    """A briefing is not put together while the plan or the time behind it changes."""
    await conn.execute(
        "select pg_advisory_xact_lock(hashtextextended('briefings:' || %s::text, 0))", (reader_id,)
    )


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as error:
        raise ApiError(422, "bad_timezone", "This time zone is not known.") from error


def local_day(timezone: str) -> date:
    return datetime.now(zone(timezone)).date()


async def open_book(
    conn: Connection, reader_id: UUID, book_id: UUID | None = None
) -> dict[str, Any] | None:
    """The book that the reader read last and has not finished, or the one that they chose."""
    return await (
        await conn.execute(
            "select b.id, b.title, r.current_seq, r.furthest_seq, r.current_passage_id,"
            " extract(day from now() - r.updated_at)::int as days_away"
            " from reading_progress r join books b on b.id = r.book_id"
            " where r.reader_id = %s and r.completed_at is null"
            " and (%s::uuid is null or r.book_id = %s)"
            " order by r.updated_at desc limit 1",
            (reader_id, book_id, book_id),
        )
    ).fetchone()


async def started_books(conn: Connection, reader_id: UUID, most: int) -> list[dict[str, Any]]:
    """The book that the chat is about comes first, then the open books, then the finished ones.

    The book that was chosen in the chat counts until the reader reads another book. The reader
    chooses it with /books, and a message about another book moves it too.
    """
    return await (
        await conn.execute(
            "select b.id, b.title, r.completed_at is not null as finished"
            " from reading_progress r join books b on b.id = r.book_id"
            " left join telegram_links l on l.reader_id = r.reader_id and l.book_id = r.book_id"
            "  and not exists (select 1 from reading_progress o where o.reader_id = r.reader_id"
            "   and o.book_id <> r.book_id and o.updated_at > l.chosen_at)"
            " where r.reader_id = %s"
            " order by l.book_id is null, r.completed_at is not null, r.updated_at desc limit %s",
            (reader_id, most),
        )
    ).fetchall()


async def chat_book(conn: Connection, reader_id: UUID) -> dict[str, Any] | None:
    books = await started_books(conn, reader_id, 1)
    return books[0] if books else None


async def follow_message(conn: Connection, reader_id: UUID, book_id: UUID) -> None:
    """A message about this book was sent, so the answer of the reader is about it too."""
    now = await chat_book(conn, reader_id)
    if now is None or now["id"] != book_id:
        await choose_book(conn, reader_id, book_id)


async def choose_book(conn: Connection, reader_id: UUID, book_id: UUID) -> None:
    await conn.execute(
        "update telegram_links set book_id = %s, chosen_at = now() where reader_id = %s"
        " and exists (select 1 from books where id = %s)",  # It can be deleted in this second.
        (book_id, reader_id, book_id),
    )


async def week(conn: Connection, reader_id: UUID, timezone: str) -> dict[str, Any]:
    """The last seven local days: only what the sessions show, and no judgement."""
    rows = await (
        await conn.execute(
            "with days as (select generate_series((now() at time zone %(tz)s)::date - 6,"
            "  (now() at time zone %(tz)s)::date, interval '1 day')::date as day)"
            " select days.day, count(s.id) > 0 as read, coalesce(sum(extract(epoch from"
            "  coalesce(s.ended_at, s.last_activity_at) - s.started_at)), 0)::float as seconds"
            " from days left join reading_sessions s on s.reader_id = %(reader)s"
            "  and (s.started_at at time zone %(tz)s)::date = days.day"
            " group by days.day order by days.day",
            {"tz": timezone, "reader": reader_id},
        )
    ).fetchall()
    return {
        "days": [row["read"] for row in rows],
        "minutes": round(sum(row["seconds"] for row in rows) / 60),
    }
