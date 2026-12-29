"""Streak, freezes, goals and milestones: counted from the sessions, with no table of their own."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from conftest import Reader

from mitro.companion.habits import FREEZE_EVERY, FREEZES_MOST, milestones, walk

TODAY = date(2026, 12, 29)


def back(*days_ago: int) -> set[date]:
    return {TODAY - timedelta(days=n) for n in days_ago}


def test_no_reading_has_no_streak() -> None:
    state = walk(set(), TODAY)
    assert (state.current, state.longest, state.freezes) == (0, 0, 0)


def test_today_is_open_until_midnight() -> None:
    # Read the last three days, not yet today: the streak lives and is not longer.
    assert walk(back(1, 2, 3), TODAY).current == 3
    assert walk(back(0, 1, 2, 3), TODAY).current == 4


def test_a_missed_day_without_a_freeze_ends_the_streak() -> None:
    state = walk(back(0, 1, 3, 4, 5), TODAY)
    assert (state.current, state.longest) == (2, 3)


def test_seven_days_earn_a_freeze_that_a_missed_day_uses() -> None:
    days = back(*range(2, 2 + FREEZE_EVERY))  # Seven days in a row, ending two days ago.
    state = walk(days | back(0), TODAY)
    assert state.frozen == [TODAY - timedelta(days=1)]
    assert (state.current, state.freezes) == (FREEZE_EVERY + 1, 0)


def test_freezes_have_a_limit() -> None:
    state = walk(back(*range(1, 1 + FREEZE_EVERY * 5)), TODAY)
    assert state.freezes == FREEZES_MOST


def test_two_missed_days_with_one_freeze_end_the_streak() -> None:
    state = walk(back(*range(3, 3 + FREEZE_EVERY)), TODAY)
    assert state.current == 0 and state.longest == FREEZE_EVERY


def test_milestones_keep_the_day_they_were_reached() -> None:
    state = walk(back(*range(0, 3)), TODAY)
    found = milestones(
        state,
        [TODAY - timedelta(days=1)],
        [(TODAY - timedelta(days=2), 1800.0), (TODAY, 1800.0)],
    )
    by = {(one["kind"], one["count"]): one for one in found}
    assert by["streak", 3]["reached_on"] == TODAY
    assert by["streak", 7] == {"kind": "streak", "count": 7, "now": 3, "reached_on": None}
    assert by["books", 1]["reached_on"] == TODAY - timedelta(days=1)
    assert by["books", 3]["now"] == 1 and by["books", 3]["reached_on"] is None
    assert by["hours", 1]["reached_on"] == TODAY


def test_the_reader_sees_the_habits_of_today(reader: Reader, book: str) -> None:
    found = reader.ok("GET", "/companion/habits")
    streak = found["streak"]
    assert streak["current"] == 1 and streak["read_today"] and not streak["at_risk"]
    assert found["goal"]["goal"] == 15 and found["year"]["goal"] == 0
    assert len(found["milestones"]) > 0


def test_a_streak_that_ends_tonight_is_at_risk(sql: Any, reader: Reader, book: str) -> None:
    sql(
        "update reading_sessions set started_at = started_at - interval '1 day',"
        " last_activity_at = last_activity_at - interval '1 day',"
        " ended_at = ended_at - interval '1 day' where reader_id = %s",
        reader.id,
    )
    streak = reader.ok("GET", "/companion/habits")["streak"]
    assert streak["current"] == 1 and streak["at_risk"] and not streak["read_today"]


def test_the_yearly_goal_is_a_setting(reader: Reader) -> None:
    assert (
        reader.ok("PATCH", "/companion/settings", json={"yearly_books": 12})["yearly_books"] == 12
    )
    assert reader.ok("GET", "/companion/habits")["year"]["goal"] == 12
    assert reader.ok("PATCH", "/companion/settings", json={"yearly_books": 0})["yearly_books"] == 0
    assert (
        reader.request("PATCH", "/companion/settings", json={"yearly_books": 400}).status_code
        == 422
    )
