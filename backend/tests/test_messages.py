"""Which message comes on which day, and what it says."""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from conftest import (
    ROOT,
    FakeSarvam,
    FakeTelegram,
    Reader,
    chat_id,
    link,
    morning,
    next_day,
    press,
    run_tick,
    sunday,
    update,
)
from test_companion import brief, send

from mitro.companion.messages import quoted
from mitro.companion.pause import pause_days, wants_again


def sent_on(reader: Reader, sarvam: FakeSarvam, sql: Any, days: range) -> dict[int, str]:
    """One run of the schedule on each day after the last reading, and what the reader got."""
    got = {}
    for day in days:
        next_day(sql, reader)
        sarvam.chat = [brief()]
        counts = run_tick(reader)
        assert counts["failed"] == 0  # On a silent day nothing is even begun.
        if counts["sent"]:
            row = sql(
                "select kind, about from deliveries where reader_id = %s"
                " order by local_date desc limit 1",
                reader.id,
            )[0]
            got[day] = " ".join(filter(None, (row["kind"], row["about"])))
    return got


def mark(reader: Reader, book: str, words: str, note: str | None = None) -> str:
    """Highlight these words, like a reader in the app."""
    passage = next(p for p in reader.passages(book) if words in p["content"])
    start = passage["content"].index(words)
    body = {
        "id": str(uuid.uuid4()),
        "passage_id": passage["id"],
        "start_offset": start,
        "end_offset": start + len(words),
        "note": note,
    }
    return reader.ok("POST", f"/books/{book}/highlights", json=body)["id"]


def last_kind(sql: Any, reader: Reader) -> str:
    query = "select kind from deliveries where reader_id = %s order by local_date desc limit 1"
    return sql(query, reader.id)[0]["kind"]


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


# Pause ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "days"),
    [
        ("Not today", 1),
        ("later.", 1),
        ("remind me tomorrow", 1),
        ("I’m busy today", 1),
        ("no more messages today please", None),  # Not understood, so nothing is changed.
        ("no messages today", 1),
        ("pause", 7),
        ("Please pause the messages", 7),
        ("Pause for a week", 7),
        ("stop the messages for three days", 3),
        ("no messages for the next 2 weeks", 14),
        ("take a break for a month", 30),
        ("pause for 400 days", 30),
        ("ಇವತ್ತು ಬೇಡ", 1),
        ("ನಾಳೆ ನೆನಪಿಸಿ", 1),
        ("ಮೂರು ದಿನ ಸಂದೇಶ ಬೇಡ", 3),
        ("ಒಂದು ವಾರ ಬೇಡ", 7),
        ("आज नहीं", 1),
        ("कल याद दिलाना", 1),
        ("एक हफ़्ते तक मैसेज मत भेजो", 7),
        ("3 दिन रुको", 3),
        ("/pause", 7),
        ("/pause 3", 3),
        ("/PAUSE for 0 days", 1),
        ("no", None),
        ("No, the steps were dark", None),
        ("Later she found the letter", None),
        ("Tomorrow the ferryman comes", None),
        ("She needs a break for three days", None),
        ("Three days without a message made me sad", None),
        ("pause for 10 minutes", None),
        ("ಇವತ್ತು ದೀಪ ಬೇಡ ಎಂದು ಮೀರಾ ಹೇಳಿದಳು", None),
        ("आज नहीं तो कल वह लौटेगा", None),
    ],
)
def test_a_wish_for_quiet_is_understood(text: str, days: int | None) -> None:
    assert pause_days(text) == days


@pytest.mark.parametrize(
    ("text", "again"),
    [
        ("resume the messages", True),
        ("Start again", True),
        ("send me messages again", True),
        ("ಮತ್ತೆ ಸಂದೇಶ ಕಳುಹಿಸಿ", True),
        ("मैसेज फिर से शुरू करो", True),
        ("She will resume her walk", False),
        ("start", False),
        ("The messages start again in the last chapter", False),
    ],
)
def test_a_wish_for_messages_is_understood(text: str, again: bool) -> None:
    assert wants_again(text) is again


def test_a_pause_is_quiet_for_its_days_and_then_ends(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    chat = chat_id()
    link(reader, chat)
    next_day(sql, reader, 3)
    run_tick(reader)
    assert telegram.buttons["Pause for a week"] == "/pause 7"
    press(reader, chat, "/pause 7")
    assert telegram.text.startswith("No messages for 7 days.")
    # Day 7 of the absence is day 4 of the pause. The message about it comes when the pause ends.
    assert sent_on(reader, sarvam, sql, range(4, 16)) == {10: "away 7", 14: "away 14"}
    assert reader.ok("GET", "/companion/settings")["paused_until"] is None


def test_not_today_is_for_today_only_and_resume_ends_a_pause(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    chat = chat_id()
    link(reader, chat)
    next_day(sql, reader)
    update(reader, chat, text="Not today")
    assert "can come tomorrow" in telegram.text
    assert run_tick(reader) == {"sent": 0, "failed": 0}
    update(reader, chat, text="/resume")
    assert "on again" in telegram.text
    sarvam.chat = [brief()]
    assert run_tick(reader)["sent"] == 1


def test_an_order_about_messages_needs_no_book(reader: Reader, telegram: FakeTelegram) -> None:
    chat = chat_id()
    link(reader, chat)
    for text, says in (("/pause", "7 days"), ("/resume", "on again"), ("stop it", "are off")):
        update(reader, chat, text=text)
        assert says in telegram.text


def test_a_pause_never_turns_the_messages_on(
    reader: Reader, telegram: FakeTelegram, book: str
) -> None:
    assert send(reader, book, "resume the messages")["text"].startswith("No Telegram chat")
    link(reader, chat_id())
    assert send(reader, book, "stop")["kind"] == "paused"
    assert send(reader, book, "not today")["kind"] == "paused"
    state = reader.ok("GET", "/companion/settings")
    assert (state["push_enabled"], state["paused_until"]) == (False, None)
    assert send(reader, book, "resume the messages")["kind"] == "resumed"
    assert reader.ok("GET", "/companion/settings")["push_enabled"] is True
    assert reader.ok("GET", "/history")["reflections"] == []


def test_a_pause_in_the_settings_and_a_new_link_that_ends_it(
    reader: Reader, telegram: FakeTelegram, sql: Any
) -> None:
    chat = chat_id()
    link(reader, chat)
    paused = reader.ok("PATCH", "/companion/settings", json={"pause_days": 7})["paused_until"]
    today = sql("select (now() at time zone 'Asia/Kolkata')::date as day")[0]["day"]
    assert date.fromisoformat(paused) == today + timedelta(days=7)
    for bad in (-1, 31):
        body = {"pause_days": bad}
        assert reader.request("PATCH", "/companion/settings", json=body).status_code == 422
    assert reader.ok("PATCH", "/companion/settings", json={"pause_days": 0})["paused_until"] is None
    reader.ok("PATCH", "/companion/settings", json={"pause_days": 7})
    update(reader, chat, text="/stop")
    link(reader, chat)
    assert reader.ok("GET", "/companion/settings")["paused_until"] is None


def test_a_pause_stops_a_message_that_is_being_made(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    next_day(sql, reader)

    def pause_now(_: str) -> str:
        sql("update companion_settings set paused_until = current_date + 5 where reader_id = %s",
            reader.id)  # fmt: skip
        return brief()

    sarvam.chat = [pause_now]
    before = len(telegram.sent)
    assert run_tick(reader)["sent"] == 0 and len(telegram.sent) == before
    # The briefing was made, and then held back.
    rows = sql("select status, error_code from deliveries where reader_id = %s", reader.id)
    assert rows == [{"status": "skipped", "error_code": "stopped"}]


def test_a_reader_cannot_pause_someone_else(
    reader: Reader, telegram: FakeTelegram, new_reader: Callable[[], Reader]
) -> None:
    link(reader, chat_id())
    new_reader().ok("PATCH", "/companion/settings", json={"pause_days": 7})
    assert reader.ok("GET", "/companion/settings")["paused_until"] is None


# The week ---------------------------------------------------------------------------------


def test_sunday_looks_back_at_the_week(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    mark(reader, book, "the evening power cut")
    mark(reader, book, "It was written in green ink.")
    next_day(sql, reader)
    sql(
        "update reading_sessions set ended_at = started_at + interval '24 minutes',"
        " end_reason = 'closed' where reader_id = %s",
        reader.id,
    )
    sunday(sql, True)
    before = len(sarvam.requests)
    assert run_tick(reader) == {"sent": 1, "failed": 0}
    assert telegram.text == (
        "You read on 1 of the last 7 days. That is about 24 minutes in all.\n\n"
        "The last line that you marked, in The Lamp of Hampi: “It was written in green ink.”\n\n"
        "You stopped in The Lamp of Hampi, in CHAPTER TWO. In about 2 minutes you can finish this"
        " chapter and start the next one."
    )
    assert list(telegram.buttons) == ["Continue reading", "Story so far"]
    assert len(sarvam.requests) == before
    assert run_tick(reader) == {"sent": 0, "failed": 0}  # It is the message of this day.


def test_three_days_away_count_more_than_sunday(
    reader: Reader, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    next_day(sql, reader, 3)
    sunday(sql, True)
    run_tick(reader)
    assert last_kind(sql, reader) == "away"


def test_a_week_without_a_session_has_the_usual_briefing(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    next_day(sql, reader)
    sql("delete from reading_sessions where reader_id = %s", reader.id)
    sunday(sql, True)
    sarvam.chat = [brief()]
    run_tick(reader)
    assert last_kind(sql, reader) == "briefing"


def test_the_week_is_also_for_a_reader_who_finished_every_book(
    reader: Reader, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    reader.read_to(book, "twenty years at sea")
    next_day(sql, reader)
    sql(
        "update reading_progress set completed_at = now() - interval '9 days' where reader_id = %s",
        reader.id,
    )
    sunday(sql, True)
    run_tick(reader)
    assert telegram.text.startswith("You read on 1 of the last 7 days.")
    assert "You stopped" not in telegram.text and telegram.buttons == {}


def test_the_week_ends_on_sunday(telegram: FakeTelegram, sql: Any) -> None:
    name = "supabase/migrations/20261227223000_weekly_look_back.sql"
    text = (ROOT / name).read_text(encoding="utf-8")
    made = re.search(r"create (function app\.ends_week.*?\$\$;)", text, re.DOTALL)
    assert made
    sql(f"create or replace {made[1]}")
    days = [date(2027, 1, 1) + timedelta(days=n) for n in range(7)]
    ends = [day for day in days if sql("select app.ends_week(%s) as it", day)[0]["it"]]
    assert ends == [date(2027, 1, 3)]


def test_long_marked_words_are_cut_and_never_changed() -> None:
    assert quoted("green ink") == "“green ink”"
    assert quoted("“Who lit this lamp?”") == "“Who lit this lamp?”"
    long = "The lamp of the temple was dark and the steps were old " * 9
    cut = quoted(long)
    assert len(cut) <= 203 and cut.endswith("…”") and long.startswith(cut[1:-2])


# Almost finished --------------------------------------------------------------------------


def long_book(title: str = "The Long Lamp") -> str:
    """Three chapters of about 11 minutes, each in 20 passages of 100 words, and a short one."""
    text = f"Title: {title}\nAuthor: Test Author\nLanguage: English\n"
    for chapter in ("ONE", "TWO", "THREE"):
        text += f"\nCHAPTER {chapter}\n"
        for n in range(1, 21):
            text += f"\nIn part {n} of {chapter} the lamp" + " burned" * 91 + ".\n"
    return text


@pytest.fixture
def long(reader: Reader) -> str:
    return reader.import_story(long_book())


def test_the_end_of_a_chapter_is_told_when_it_is_near(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, long: str, sql: Any
) -> None:
    link(reader, chat_id())
    reader.read_to(long, "In part 13 of ONE")
    next_day(sql, reader)
    before = len(sarvam.requests)
    assert run_tick(reader) == {"sent": 1, "failed": 0}
    assert telegram.text == (
        "You are about 4 minutes from the end of CHAPTER ONE, in The Long Lamp."
    )
    assert list(telegram.buttons) == ["Continue reading", "Story so far"]
    assert last_kind(sql, reader) == "almost" and len(sarvam.requests) == before


def test_the_end_of_a_chapter_is_told_only_once(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, long: str, sql: Any
) -> None:
    link(reader, chat_id())
    kinds = []
    # The reader comes back each day. Day 2 is the same chapter, day 3 is too soon for a new one.
    for part in (
        "In part 13 of ONE",
        "In part 15 of ONE",
        "In part 13 of TWO",
        "In part 15 of TWO",
    ):
        reader.read_to(long, part)
        next_day(sql, reader)
        sarvam.chat = [brief()]
        run_tick(reader)
        kinds.append(last_kind(sql, reader))
    assert kinds == ["almost", "briefing", "briefing", "almost"]


def test_the_last_chapter_is_the_end_of_the_book(
    reader: Reader, telegram: FakeTelegram, long: str, sql: Any
) -> None:
    link(reader, chat_id())
    reader.read_to(long, "In part 18 of THREE")
    next_day(sql, reader)
    run_tick(reader)
    assert telegram.text == (
        "You are about 2 minutes from the end of The Long Lamp. This is the last chapter."
    )


@pytest.mark.parametrize("where", ["In part 8 of ONE", "In part 20 of ONE", "a jump"])
def test_no_end_is_told_when_it_is_not_near(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, long: str, sql: Any, where: str
) -> None:
    link(reader, chat_id())
    if where == "a jump":
        reader.read_to(long, "In part 2 of ONE")
        far = next(p for p in reader.passages(long) if "In part 18 of TWO" in p["content"])
        reader.move(long, far["id"], "jump")
    else:
        reader.read_to(long, where)
    next_day(sql, reader)
    sarvam.chat = [brief()]
    run_tick(reader)
    assert last_kind(sql, reader) == "briefing"


# An old highlight -------------------------------------------------------------------------


def days_of_reading(
    reader: Reader, sarvam: FakeSarvam, sql: Any, book: str, days: int
) -> list[str]:
    """The reader reads the same page each day. The kinds of the messages, in order."""
    kinds = []
    for _ in range(days):
        reader.read_to(book, "torn letter")
        next_day(sql, reader)
        sarvam.chat = [brief()]
        run_tick(reader)
        kinds.append(last_kind(sql, reader))
    return kinds


def test_an_old_highlight_comes_back_once_with_its_note(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    marked = mark(reader, book, "the evening power cut", "This is my street in summer.")
    next_day(sql, reader, 30)
    before = len(sarvam.requests)
    assert days_of_reading(reader, sarvam, sql, book, 1) == ["highlight"]
    assert telegram.text == (
        "4 weeks ago you marked this in The Lamp of Hampi:\n“the evening power cut”\n\n"
        "Your note: This is my street in summer.\n\n"
        "You stopped in The Lamp of Hampi, in CHAPTER TWO. In about 2 minutes you can finish this"
        " chapter and start the next one."
    )
    seq = next(p["seq"] for p in reader.passages(book) if "power cut" in p["content"])
    assert telegram.buttons["Open that page"].endswith(f"/read/{book}?at={seq}")
    assert len(sarvam.requests) == before
    about = sql("select about from deliveries where reader_id = %s", reader.id)
    assert about == [{"about": marked}]
    assert "highlight" not in days_of_reading(reader, sarvam, sql, book, 8)


def test_words_marked_without_memory_do_not_come_back(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    reader.headers["x-mitro-memory"] = "off"
    mark(reader, book, "the evening power cut", "This is my street in summer.")
    del reader.headers["x-mitro-memory"]
    next_day(sql, reader, 30)
    assert "highlight" not in days_of_reading(reader, sarvam, sql, book, 2)
    assert "power cut" not in telegram.text


def test_old_highlights_come_one_a_week_and_a_note_goes_first(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    mark(reader, book, "the parrot on the wall")
    next_day(sql, reader)
    mark(reader, book, "a brass lamp", "Like the one of my grandmother.")
    next_day(sql, reader, 25)
    mark(reader, book, "green ink")  # Too new.
    kinds = days_of_reading(reader, sarvam, sql, book, 1)
    assert "a brass lamp" in telegram.text
    kinds += days_of_reading(reader, sarvam, sql, book, 7)
    assert kinds == ["highlight", *["briefing"] * 6, "highlight"]
    assert "the parrot on the wall" in telegram.text and "Your note" not in telegram.text


def test_an_old_highlight_of_another_book_waits_until_that_book_is_finished(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    other = reader.import_story(long_book())
    reader.read_to(other, "In part 2 of ONE")
    mark(reader, other, "In part 2 of ONE")
    next_day(sql, reader, 30)
    assert days_of_reading(reader, sarvam, sql, book, 1) == ["briefing"]
    sql("update reading_progress set completed_at = now() - interval '9 days'"
        " where reader_id = %s and book_id = %s", reader.id, other)  # fmt: skip
    assert days_of_reading(reader, sarvam, sql, book, 1) == ["highlight"]
    # Days of reading in a row: the streak line stands under the message.
    message = telegram.text.split("\n\nYour 2-day streak")[0]
    assert message.endswith("you marked this in The Long Lamp:\n“In part 2 of ONE”")
    assert list(telegram.buttons) == ["Open that page"]


def test_a_very_long_note_is_cut_between_words(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    mark(reader, book, "a brass lamp", "remember " * 400)
    next_day(sql, reader, 22)
    days_of_reading(reader, sarvam, sql, book, 1)
    note = telegram.text.split("Your note: ")[1].split("\n\n")[0]
    assert note.endswith("remember…") and 580 < len(note) <= 601


def test_a_highlight_of_someone_else_never_comes(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any,
    shared_book: str, new_reader: Callable[[], Reader],
) -> None:  # fmt: skip
    other = new_reader()
    other.read_to(shared_book, "brass lamp")
    mark(other, shared_book, "a brass lamp", "My secret.")
    next_day(sql, other, 30)
    link(reader, chat_id())
    reader.read_to(shared_book, "torn letter")
    next_day(sql, reader)
    sarvam.chat = [brief()]
    run_tick(reader)
    assert last_kind(sql, reader) == "briefing" and "secret" not in str(telegram.calls)


# Finished ---------------------------------------------------------------------------------


@pytest.fixture
def finished(reader: Reader, book: str, sql: Any) -> str:
    sql("delete from books where owner_id is null")  # A shared book of an earlier test.
    link(reader, chat_id())
    reader.read_to(book, "twenty years at sea")
    return book


def test_a_finished_book_asks_for_a_last_thought_once(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, finished: str, sql: Any
) -> None:
    before = len(sarvam.requests)
    assert sent_on(reader, sarvam, sql, range(1, 20)) == {1: f"finished {finished}"}
    assert telegram.text == (
        "You finished The Lamp of Hampi. If you want to keep a last thought about it, write it or"
        " say it here."
    )
    assert telegram.buttons == {"Story so far": f"/recap {finished}"}
    assert len(sarvam.requests) == before


def test_the_last_thought_goes_to_the_finished_book(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, finished: str, sql: Any
) -> None:
    other = reader.import_story(long_book())
    reader.read_to(other, "In part 2 of ONE")
    next_day(sql, reader)
    sunday(sql, True)  # The end of a book counts more than the week.
    assert run_tick(reader)["sent"] == 1
    assert telegram.text.endswith("\n\nThe Long Lamp is still open, at your place.")
    assert telegram.buttons["Continue reading"].endswith(f"/read/{other}")
    chat = sql("select chat_id from telegram_links where reader_id = %s", reader.id)[0]["chat_id"]
    update(reader, chat, text="I did not expect the grandfather")
    kept = reader.ok("GET", "/history")["reflections"]
    assert [row["book_id"] for row in kept] == [finished]
    # The next message is about the open book. So are the words that come after it.
    sunday(sql, False)
    assert sent_on(reader, sarvam, sql, range(2, 4)) == {3: "away 3"}
    assert "The Long Lamp" in telegram.text
    update(reader, chat, text="The lamp burns a long time")
    kept = reader.ok("GET", "/history")["reflections"]
    assert {row["payload"]["text"]: row["book_id"] for row in kept} == {
        "I did not expect the grandfather": finished,
        "The lamp burns a long time": other,
    }


def test_a_finished_message_that_did_not_arrive_changes_nothing(
    reader: Reader, telegram: FakeTelegram, finished: str, sql: Any
) -> None:
    other = reader.import_story(long_book())
    reader.read_to(other, "In part 2 of ONE")
    next_day(sql, reader)
    telegram.fail = httpx.ConnectError("no")
    assert run_tick(reader)["failed"] == 1
    telegram.fail = None
    chat = sql("select chat_id from telegram_links where reader_id = %s", reader.id)[0]["chat_id"]
    update(reader, chat, text="The lamp burns a long time")
    kept = reader.ok("GET", "/history")["reflections"]
    assert [row["book_id"] for row in kept] == [other]


def test_a_book_that_is_not_started_can_come_next(
    reader: Reader, telegram: FakeTelegram, finished: str, sql: Any
) -> None:
    other = reader.import_story(long_book())
    next_day(sql, reader)
    run_tick(reader)
    assert "The Long Lamp is in your library. You have not started it." in telegram.text
    assert telegram.buttons["Start reading"].endswith(f"/read/{other}")


def test_a_book_that_was_finished_long_ago_is_not_news(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, finished: str, sql: Any
) -> None:
    next_day(sql, reader, 4)
    assert sent_on(reader, sarvam, sql, range(5, 8)) == {}


# Streak ------------------------------------------------------------------------------------


def test_a_streak_that_ends_tonight_is_said_under_the_message(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    # A second reading day before the first one, then the next morning without reading.
    sql(
        "insert into reading_sessions (id, reader_id, book_id, started_at, last_activity_at,"
        " ended_at, end_reason, start_seq, end_seq) select gen_random_uuid(), reader_id, book_id,"
        " started_at - interval '1 day', last_activity_at - interval '1 day',"
        " coalesce(ended_at, last_activity_at) - interval '1 day', 'closed', start_seq, end_seq"
        " from reading_sessions where reader_id = %s",
        reader.id,
    )
    next_day(sql, reader)
    sarvam.chat = [brief()]
    assert run_tick(reader)["sent"] == 1
    assert telegram.text.endswith(
        "\n\nYour 2-day streak ends at midnight. A few minutes of reading today keeps it."
    )


def test_one_reading_day_gets_no_streak_warning(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    link(reader, chat_id())
    next_day(sql, reader)
    sarvam.chat = [brief()]
    assert run_tick(reader)["sent"] == 1
    assert "streak" not in telegram.text
