"""Questions about a day or a reading session: "What did I write about the guide last Sunday?" """

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from conftest import MINE_REPLY, FakeSarvam, Reader
from test_memory import correct, memories, say
from test_versions import learn

from mitro.ai.validation import NOTHING_KEPT_ANSWER, WHICH_DAY_ANSWER
from mitro.languages import CODES
from mitro.memory.when import asks_change, asks_first, between, named

WEDNESDAY = date(2026, 12, 30)
INDIA = ZoneInfo("Asia/Kolkata")


def days(*numbers: int) -> tuple[date, date]:
    first, last = numbers[0], numbers[-1]
    return date(2026, 12, first), date(2026, 12, last)


# What a phrase means on Wednesday, 30 December 2026.
SAID = {
    "What did I write today?": days(30),
    "What did I write about the guide yesterday?": days(29),
    "What did I say the day before yesterday?": days(28),
    "What did I ask three days ago?": days(27),
    "What did I write about the guide last Sunday?": days(27),
    "What did I write last Wednesday?": days(23),
    "On Monday, what did I ask?": days(28),
    "What did I note on Tuesday of last week?": days(22),
    "What did I write last week?": days(21, 27),
    "What did I ask this week?": days(28, 30),
    "What did I note in the last 3 days?": days(27, 30),
    "What did I write 2 weeks ago?": days(14, 20),
    "What did I write this month?": days(1, 30),
    "What did I write last month?": (date(2026, 11, 1), date(2026, 11, 30)),
    "What did I write on 12 March?": (date(2026, 3, 12), date(2026, 3, 12)),
    "What did I write on December 31st?": (date(2025, 12, 31), date(2025, 12, 31)),
    "What did I write on 2026-12-24?": days(24),
    "What did I write on 25/12?": days(25),
    # Kannada, also in English letters
    "ನಿನ್ನೆ ನಾನು ಏನು ಬರೆದಿದ್ದೆ?": days(29),
    "ಮೊನ್ನೆ ನಾನು ಏನು ಕೇಳಿದ್ದೆ?": days(28),
    "ಕಳೆದ ಭಾನುವಾರ ನಾನು ಮಾರ್ಗದರ್ಶಿಯ ಬಗ್ಗೆ ಏನು ಬರೆದಿದ್ದೆ?": days(27),
    "ಮೂರು ದಿನಗಳ ಹಿಂದೆ ನಾನು ಏನು ಹೇಳಿದ್ದೆ?": days(27),
    "ಕಳೆದ ವಾರ ನಾನು ಏನು ಬರೆದಿದ್ದೆ?": days(21, 27),
    "ಡಿಸೆಂಬರ್ 24 ರಂದು ನಾನು ಏನು ಬರೆದಿದ್ದೆ?": days(24),
    "ninne naanu enu helidde?": days(29),
    "kaleda bhanuvara naanu enu baredidde?": days(27),
    # Hindi, also in English letters
    "मैंने कल क्या लिखा था?": days(29),
    "मैंने परसों क्या पूछा था?": days(28),
    "पिछले रविवार को मैंने गाइड के बारे में क्या लिखा था?": days(27),
    "तीन दिन पहले मैंने क्या कहा था?": days(27),
    "पिछले हफ़्ते मैंने क्या लिखा था?": days(21, 27),
    "24 दिसंबर को मैंने क्या लिखा था?": days(24),
    "maine kal kya likha tha?": days(29),
    "pichle ravivar ko maine kya likha tha?": days(27),
}


@pytest.mark.parametrize("text", SAID)
def test_a_clear_day_in_three_languages(text: str) -> None:
    found = named(text, WEDNESDAY)
    assert isinstance(found.what, tuple), found
    assert found.what[:2] == SAID[text]
    assert found.rest != text and "last" not in found.rest.split()


@pytest.mark.parametrize(
    "text",
    [
        "What did I write in my last session?",
        "What did I ask the last time I was reading?",
        "पिछले सत्र में मैंने क्या पूछा था?",
        "ಹಿಂದಿನ ಸೆಷನ್‌ನಲ್ಲಿ ನಾನು ಏನು ಕೇಳಿದ್ದೆ?",
        "ಕಳೆದ ಬಾರಿ ಓದಿದಾಗ ನಾನು ಏನು ಬರೆದಿದ್ದೆ?",
    ],
)
def test_the_session_before(text: str) -> None:
    assert named(text, WEDNESDAY).what == "session"


@pytest.mark.parametrize(
    "text",
    [
        "What did I ask a few days ago?",
        "What did I write on Wednesday?",  # Today is one.
        "What did I write on 3/4?",
        "कुछ दिन पहले मैंने क्या लिखा था?",
        "ಕೆಲವು ದಿನಗಳ ಹಿಂದೆ ನಾನು ಏನು ಬರೆದಿದ್ದೆ?",
    ],
)
def test_a_time_that_can_be_many_days(text: str) -> None:
    assert named(text, WEDNESDAY).what == "ambiguous"


@pytest.mark.parametrize(
    "text",
    [
        "What did I say about the Sunday dinner?",
        "What was my last question?",
        "What did I write about “yesterday was dark”?",
        "What did I say about him last time?",
        "What did I ask you the other day?",
        "What did I write about the 12 lamps?",
        "ನಾನು ಕೊನೆಯದಾಗಿ ಏನು ಕೇಳಿದ್ದೆ?",
        "मेरा आखिरी सवाल क्या था?",
    ],
)
def test_words_that_name_no_day(text: str) -> None:
    assert (
        named(text, WEDNESDAY) == named(text, date(2020, 1, 1)) and not named(text, WEDNESDAY).what
    )


def test_the_day_is_the_one_of_the_reader() -> None:
    what = named("What did I write yesterday?", WEDNESDAY).what
    assert isinstance(what, tuple)
    place = between(what, INDIA)
    assert place.start == datetime(2026, 12, 28, 18, 30, tzinfo=UTC)
    assert place.end == datetime(2026, 12, 29, 18, 30, tzinfo=UTC)
    assert place.label == "29.12.2026"
    night = named("What did I write last night?", WEDNESDAY).what
    assert isinstance(night, tuple)
    assert between(night, INDIA).end == datetime(2026, 12, 29, 22, 30, tzinfo=UTC)
    # In New York, this night has one hour more.
    clock = between((date(2026, 11, 1), date(2026, 11, 1), (0, 24)), ZoneInfo("America/New_York"))
    assert clock.start and clock.end and clock.end - clock.start == timedelta(hours=25)


def test_the_first_time_is_not_the_first_chapter() -> None:
    assert asks_first("When did I first write about the lamp?")
    assert asks_first("ಮೊದಲ ಬಾರಿ ನಾನು ದೀಪದ ಬಗ್ಗೆ ಏನು ಹೇಳಿದೆ?")
    assert asks_first("मैंने पहली बार दीपक के बारे में क्या कहा था?")
    assert not asks_first("What did I say about the first chapter?")


@pytest.mark.parametrize(
    "question",
    [
        "What did I first think of the guide and what did I think later?",
        "How did my opinion of the guard change?",
        "मैंने पहले क्या सोचा और बाद में क्या लिखा?",
        "मैंने शुरू में क्या सोचा और आख़िर में क्या कहा?",
        "ಮೊದಲ ಸಲ ಏನು ಅಂದುಕೊಂಡೆ ಮತ್ತು ನಂತರ ಏನು ಬರೆದೆ?",
    ],
)
def test_a_comparison_needs_both_times(question: str) -> None:
    assert asks_change(question)
    assert not asks_first(question)


def test_a_quoted_comparison_is_not_a_request_to_compare() -> None:
    question = "When did I first write “what changed over time”?"
    assert not asks_change(question)
    assert asks_first(question)
    assert not asks_change("When did I first write about the change of guard?")


def test_every_language_can_ask_back() -> None:
    assert set(WHICH_DAY_ANSWER) == set(CODES)
    assert all("“" in text and text != WHICH_DAY_ANSWER["en"] for code, text in
               WHICH_DAY_ANSWER.items() if code != "en")  # fmt: skip


# With saved words ---------------------------------------------------------------------------


@pytest.fixture
def book(reader: Reader) -> str:
    book = reader.import_story()
    reader.read_to(book, "brass lamp")
    return book


def at(sql: Any, event_id: str, days: float) -> None:
    """The event stands so many days before now."""
    sql("alter table reader_events disable trigger user")
    sql(
        "update reader_events set created_at = created_at - %s * interval '1 day'"
        " where event_id = %s",
        days,
        event_id,
    )
    sql("alter table reader_events enable trigger user")


def look(
    reader: Reader, sarvam: FakeSarvam, book: str, question: str, **more: Any
) -> dict[str, Any]:
    response = reader.ask(book, question, **{"answer_language": "en", **more})
    assert response.is_success, response.text
    return response.json()


def words(answer: dict[str, Any]) -> list[str]:
    return [m["text"] for m in answer["memories"]]


GUIDE = "The lamp guide is lying."


def test_two_equal_comments_are_told_apart_by_their_day(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    old, new = say(reader, GUIDE, None, book), say(reader, GUIDE, None, book)
    at(sql, old, 3)
    today = datetime.now(INDIA).date()
    question = "What did I write about the lamp three days ago?"
    answer = look(reader, sarvam, book, question)
    assert [m["event_id"] for m in answer["memories"]] == [old]
    said = datetime.fromisoformat(answer["memories"][0]["created_at"]).astimezone(INDIA)
    assert said.date() == today - timedelta(days=3)
    assert "three days ago" not in sarvam.routed[-1]
    answer = look(reader, sarvam, book, "What did I write about the lamp today?")
    assert [m["event_id"] for m in answer["memories"]] == [new]


def test_an_old_event_outside_the_newest_ones_is_found(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    first = say(reader, "Nobody tells the truth here.", None, book)
    old = say(reader, "He walks too fast.", None, book)
    at(sql, first, 80)
    at(sql, old, 40)
    for i in range(35):
        at(sql, say(reader, f"Thought number {i} about something else.", None, book), 1 + i / 10)
    day = datetime.now(INDIA).date() - timedelta(days=40)
    answer = look(reader, sarvam, book, f"What did I write on {day.isoformat()}?")
    assert words(answer) == ["He walks too fast."]


def test_no_other_day_takes_the_place_of_an_empty_one(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    at(sql, say(reader, GUIDE, None, book), 3)
    yesterday = datetime.now(INDIA).date() - timedelta(days=1)
    answer = look(reader, sarvam, book, "What did I write about the lamp yesterday?")
    label = f"{yesterday.day}.{yesterday.month}.{yesterday.year}"
    assert answer["memories"] == []
    assert answer["answer"] == f"{NOTHING_KEPT_ANSWER['en']} ({label})"


def test_a_session_over_midnight_is_one_session(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    older, last = reader.open(book), ""
    say(reader, "An older thought about the lamp.", older, book)
    last = reader.open(book)
    before = say(reader, "The lamp is a promise.", last, book)
    after = say(reader, "The lamp is a warning.", last, book)
    # Midnight in India stands between the two.
    night = datetime.now(INDIA).replace(hour=0, minute=0, second=0, microsecond=0)
    sql("alter table reader_events disable trigger user")
    for event, moment in ((before, -5), (after, 5)):
        sql(
            "update reader_events set created_at = %s where event_id = %s",
            night - timedelta(days=1) + timedelta(minutes=moment),
            event,
        )
    sql("alter table reader_events enable trigger user")
    now = reader.open(book)
    answer = look(reader, sarvam, book, "What did I write in my last session?", session_id=now)
    assert words(answer) == ["The lamp is a promise.", "The lamp is a warning."]
    # The calendar still tells the two days apart.
    answer = look(reader, sarvam, book, "What did I write yesterday?", session_id=now)
    assert words(answer) == ["The lamp is a warning."]


def test_a_page_that_was_only_opened_is_no_session(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    fresh = reader.import_story("CHAPTER ONE\n\nMeera kept another lamp in the red house.")
    first = reader.open(fresh)
    answer = look(reader, sarvam, fresh, "What did I ask in my last session?", session_id=first)
    assert answer["memories"] == [] and answer["status"] == "not_in_text"
    say(reader, GUIDE, first, fresh)
    reader.open(fresh)
    now = reader.open(fresh)
    answer = look(reader, sarvam, fresh, "What did I write in my last session?", session_id=now)
    assert words(answer) == [GUIDE]


def test_the_first_time_about_a_thing_is_the_oldest_one_that_names_it(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    at(sql, say(reader, "Everybody here is tired.", None, book), 90)
    at(sql, say(reader, "The lamp looks cheap to me.", None, book), 60)
    for i in range(34):
        at(sql, say(reader, f"The lamp again, thought {i}.", None, book), 1 + i / 10)
    answer = look(reader, sarvam, book, "When did I first write about the lamp?")
    shown = sarvam.routed[-1]
    assert "The lamp looks cheap to me." in shown
    sarvam.own = "\n".join([MINE_REPLY, f"{_ref(shown, 'cheap')} | a lamp | YES"])
    answer = look(reader, sarvam, book, "When did I first write about the lamp?")
    assert words(answer) == ["The lamp looks cheap to me."]


def _ref(prompt: str, words: str) -> str:
    before = prompt.split(words)[0]
    return before.rsplit('<note ref="', 1)[1].split('"')[0]


def test_an_unclear_time_is_asked_back_without_a_paid_call(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    say(reader, GUIDE, None, book)
    answer = look(reader, sarvam, book, "What did I write about the lamp a few days ago?")
    assert (answer["answer"], answer["memories"]) == (WHICH_DAY_ANSWER["en"], [])
    assert sarvam.routed == []


def test_deleted_withdrawn_and_later_words_stay_out(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    question = "What did I write about the lamp today?"
    gone = say(reader, GUIDE, None, book)
    reader.ok("DELETE", f"/events/{gone}")
    said = "The lamp makes me sad."
    say(reader, said, None, book)
    learn(reader, sarvam, "Feels sad about the lamp.", said)
    assert words(look(reader, sarvam, book, question)) == [said]
    [memory] = memories(reader)
    fixed = correct(reader, memory["id"], "The lamp makes me proud.").json()["id"]
    assert words(look(reader, sarvam, book, question)) == ["The lamp makes me proud."]
    reader.ok("POST", f"/memories/{fixed}/retraction")
    assert words(look(reader, sarvam, book, question)) == []


def test_only_up_to_here_and_the_book_stay_limits(
    reader: Reader, sarvam: FakeSarvam, book: str, shared_book: str
) -> None:
    reader.read_to(shared_book, "brass lamp")
    say(reader, "A lamp in the other book.", None, shared_book)
    early = say(reader, GUIDE, None, book)
    late = next(p for p in reader.passages(book) if "torn letter" in p["content"])
    reader.move(book, late["id"])
    say(reader, "The lamp was a trick.", None, book)
    question = "What did I write about the lamp today?"
    assert words(look(reader, sarvam, book, question)) == [GUIDE, "The lamp was a trick."]
    place = next(p["seq"] for p in reader.passages(book) if "brass lamp" in p["content"])
    answer = look(reader, sarvam, book, question, up_to_seq=place)
    assert [m["event_id"] for m in answer["memories"]] == [early]


def test_the_question_of_an_older_try_keeps_its_day(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    say(reader, GUIDE, None, book)
    key = uuid.uuid4().hex
    question = "What did I write about the lamp today?"
    first = look(reader, sarvam, book, question, idempotency_key=key)
    again = look(reader, sarvam, book, question, idempotency_key=key)
    assert words(first) == words(again) == [GUIDE]
