"""Which message comes on which day, and what it says."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from conftest import (
    FakeSarvam,
    FakeTelegram,
    Reader,
    chat_id,
    link,
    morning,
    next_day,
    run_tick,
)
from test_companion import brief


def sent_on(reader: Reader, sarvam: FakeSarvam, sql: Any, days: range) -> dict[int, str]:
    """One run of the schedule on each day after the last reading, and what the reader got."""
    got = {}
    for day in days:
        next_day(sql, reader)
        sarvam.chat = [brief()]
        if run_tick(reader)["sent"]:
            row = sql(
                "select kind, about from deliveries where reader_id = %s"
                " order by local_date desc limit 1",
                reader.id,
            )[0]
            got[day] = " ".join(filter(None, (row["kind"], row["about"])))
    return got


# Away -------------------------------------------------------------------------------------


def test_a_reader_who_stays_away_gets_four_messages_and_then_silence(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    got = sent_on(reader, sarvam, sql, range(1, 25))
    assert got == {1: "briefing", 3: "away 3", 7: "away 7", 14: "away 14"}
    # They come back, and it starts again.
    reader.read_to(book, "three mangoes")
    assert sent_on(reader, sarvam, sql, range(1, 5)) == {1: "briefing", 3: "away 3"}


def test_the_away_message_says_the_days_once_and_costs_nothing(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    next_day(sql, reader, 3)
    before = len(sarvam.requests)
    assert run_tick(reader) == {"sent": 1, "failed": 0}
    assert telegram.text == (
        "It has been 3 days since your last reading. You stopped in The Lamp of Hampi, in CHAPTER"
        " TWO. In about 2 minutes you can finish this chapter and start the next one."
    )
    assert telegram.buttons["Continue reading"].endswith(f"/read/{book}")
    assert telegram.buttons["Story so far"] == f"/recap {book}"
    assert len(sarvam.requests) == before


def test_a_missed_step_comes_on_the_next_day(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    next_day(sql, reader, 4)  # The schedule did not run on day 3.
    assert sent_on(reader, sarvam, sql, range(5, 10)) == {5: "away 3", 7: "away 7"}
    assert telegram.text.startswith("It has been 7 days")


def test_the_last_message_says_that_it_is_the_last(
    reader: Reader, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    next_day(sql, reader, 40)
    run_tick(reader)
    assert "40 days" in telegram.text and "my last message until you read again" in telegram.text


@pytest.mark.parametrize(("language", "says"), [("kn", "3 ದಿನಗಳಾಗಿವೆ"), ("hi", "3 दिन हो गए")])
def test_the_away_message_speaks_the_language_of_the_reader(
    reader: Reader, telegram: FakeTelegram, book: str, sql: Any, language: str, says: str
) -> None:
    link(reader, chat_id())
    reader.ok("PATCH", "/companion/settings", json={"answer_language": language})
    next_day(sql, reader, 3)
    run_tick(reader)
    assert says in telegram.text and "Continue reading" not in telegram.buttons


def test_the_away_message_names_no_chapter_that_is_not_read(
    reader: Reader, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    reader.move(book, reader.passages(book)[-1]["id"], "jump")
    next_day(sql, reader, 3)
    run_tick(reader)
    assert "It has been 3 days" in telegram.text and "THREE" not in telegram.text


def test_a_failed_away_message_is_tried_again_on_the_same_day(
    reader: Reader, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    next_day(sql, reader, 3)
    telegram.fail = httpx.ConnectError("no")
    assert run_tick(reader) == {"sent": 0, "failed": 1}
    telegram.fail = None
    assert run_tick(reader) == {"sent": 1, "failed": 0}
    assert run_tick(reader) == {"sent": 0, "failed": 0}


def test_days_are_the_days_of_the_calendar_of_the_reader(
    reader: Reader, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    """The last reading was late in the evening, less than 72 hours ago, but three dates back."""
    link(reader, chat_id())
    morning(sql, reader)
    sql(
        "update reading_progress p set updated_at = (((now() at time zone s.timezone)::date - 3)"
        " + time '23:30') at time zone s.timezone from companion_settings s"
        " where s.reader_id = p.reader_id and p.reader_id = %s",
        reader.id,
    )
    assert run_tick(reader)["sent"] == 1 and "3 days" in telegram.text
