"""Streak, freezes, the daily and yearly goals, and milestones. Plain code: no model, no cost.

Nothing here has its own table. Each request counts again from `reading_sessions` and
`reading_progress`, so a deleted session or book takes its days and milestones away too.

A reading day is a local day with a reading session, the same rule as the week on the Today page.
A freeze keeps the streak alive on one missed day. The reader gets one for each `FREEZE_EVERY` days
in a row, and holds at most `FREEZES_MOST`. A missed day uses one by itself.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from mitro.companion.settings import get_settings, local_day
from mitro.db import Connection
from mitro.languages import texts

FREEZE_EVERY = 7
FREEZES_MOST = 2
# A streak shorter than this gets no warning in a message: there is little to keep.
WARN_FROM = 2

STREAK_STEPS = (3, 7, 14, 30, 50, 100, 200, 365)
BOOK_STEPS = (1, 3, 5, 10, 25, 50, 100)
HOUR_STEPS = (1, 5, 10, 25, 50, 100, 250)
_STREAK = texts("streak")


@dataclass(slots=True)
class Walk:
    current: int = 0
    longest: int = 0
    freezes: int = 0
    frozen: list[date] = field(default_factory=list)
    reached: dict[int, date] = field(default_factory=dict)  # Streak step -> first day.


def walk(days: set[date], today: date) -> Walk:
    """Goes through every day from the first reading day to today.

    Today counts when the reader read today. When not, today is still open: it neither adds to the
    streak nor breaks it, and it uses no freeze.
    """
    state = Walk()
    if not days:
        return state
    day = min(days)
    while day <= today:
        if day in days:
            state.current += 1
            if state.current % FREEZE_EVERY == 0:
                state.freezes = min(FREEZES_MOST, state.freezes + 1)
            for step in STREAK_STEPS:
                if state.current >= step:
                    state.reached.setdefault(step, day)
        elif day < today:
            if state.current and state.freezes:
                state.freezes -= 1
                state.frozen.append(day)
            else:
                state.current = 0
        state.longest = max(state.longest, state.current)
        day += timedelta(days=1)
    return state


def milestones(
    state: Walk, finished: list[date], seconds_by_day: list[tuple[date, float]]
) -> list[dict[str, Any]]:
    """Every milestone, in a fixed order, with the day on which it was reached or None."""
    found: list[dict[str, Any]] = []
    for step in STREAK_STEPS:
        found.append(_step("streak", step, state.longest, state.reached.get(step)))
    for step in BOOK_STEPS:
        on = finished[step - 1] if len(finished) >= step else None
        found.append(_step("books", step, len(finished), on))
    total, hour_days = 0.0, {}
    for day, seconds in seconds_by_day:
        total += seconds
        for step in HOUR_STEPS:
            if total >= step * 3600:
                hour_days.setdefault(step, day)
    for step in HOUR_STEPS:
        found.append(_step("hours", step, int(total // 3600), hour_days.get(step)))
    return found


def _step(kind: str, count: int, now: int, on: date | None) -> dict[str, Any]:
    return {"kind": kind, "count": count, "now": min(now, count), "reached_on": on}


async def _days(conn: Connection, reader_id: UUID, timezone: str) -> list[tuple[date, float]]:
    rows = await (
        await conn.execute(
            "select (s.started_at at time zone %(tz)s)::date as day, coalesce(sum(extract(epoch"
            "  from coalesce(s.ended_at, s.last_activity_at) - s.started_at)), 0)::float as seconds"
            " from reading_sessions s where s.reader_id = %(reader)s group by 1 order by 1",
            {"tz": timezone, "reader": reader_id},
        )
    ).fetchall()
    return [(row["day"], row["seconds"]) for row in rows]


async def _finished(conn: Connection, reader_id: UUID, timezone: str) -> list[date]:
    rows = await (
        await conn.execute(
            "select (completed_at at time zone %s)::date as day from reading_progress"
            " where reader_id = %s and completed_at is not null order by completed_at",
            (timezone, reader_id),
        )
    ).fetchall()
    return [row["day"] for row in rows]


async def habits(conn: Connection, reader_id: UUID) -> dict[str, Any]:
    prefs = await get_settings(conn, reader_id)
    timezone = prefs["timezone"]
    today = local_day(timezone)
    by_day = await _days(conn, reader_id, timezone)
    finished = await _finished(conn, reader_id, timezone)
    state = walk({day for day, _ in by_day}, today)
    read_today = any(day == today for day, _ in by_day)
    today_seconds = sum(seconds for day, seconds in by_day if day == today)
    this_year = sum(1 for day in finished if day.year == today.year)
    return {
        "today": today,
        "streak": {
            "current": state.current,
            "longest": state.longest,
            "read_today": read_today,
            # The streak ends at midnight unless the reader reads, or a freeze covers the day.
            "at_risk": state.current > 0 and not read_today,
            "freezes": state.freezes,
            "freezes_most": FREEZES_MOST,
            "freeze_every": FREEZE_EVERY,
            "frozen": [day for day in state.frozen if (today - day).days < 7],
        },
        "goal": {"minutes": round(today_seconds / 60), "goal": prefs["daily_minutes"]},
        "year": {"year": today.year, "finished": this_year, "goal": prefs["yearly_books"]},
        "milestones": milestones(state, finished, by_day),
    }


async def streak_at_risk(conn: Connection, reader_id: UUID) -> int:
    """The streak that ends tonight without reading, or 0 when there is nothing to warn about."""
    found = await habits(conn, reader_id)
    streak = found["streak"]
    return streak["current"] if streak["at_risk"] and streak["current"] >= WARN_FROM else 0


async def streak_warning(conn: Connection, reader_id: UUID) -> str:
    """A last line for the message of the day, in the language of the reader, or nothing."""
    days = await streak_at_risk(conn, reader_id)
    if not days:
        return ""
    language = (await get_settings(conn, reader_id))["answer_language"]
    return "\n\n" + _STREAK[language].format(days=days)
