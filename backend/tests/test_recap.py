"""The story so far: what it may tell, what it costs, and how a reader asks for it."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import psycopg
import pytest
from conftest import (
    SUPABASE,
    FakeSarvam,
    FakeTelegram,
    Reader,
    chat_id,
    due,
    link,
    press,
    run_tick,
    update,
)
from test_companion import brief, send

from mitro.ai.retrieval import Passage
from mitro.ai.sarvam import CallLog
from mitro.ai.validation import InvalidAnswer
from mitro.companion import recap
from mitro.companion.replies import choose_way
from mitro.config import Settings

SCRIPT = {
    "en": "Meera sees something new in this part of the story.",
    "kn": "ಈ ಭಾಗದಲ್ಲಿ Meera ಹೊಸ ವಿಷಯವನ್ನು ನೋಡುತ್ತಾಳೆ.",
}


def tell(prompt: str, language: str = "en") -> str:
    """The model, with an exact quotation from the passages that it received."""
    first = re.search(r"<passage ref=\"P1\">\n(.*?)\n</passage>", prompt, re.S)
    assert first
    words = " ".join(first[1].split()[:7])
    said = SCRIPT[language].replace("story", f"story of {len(prompt)}")
    return told(said, words, "Meera")


def told(summary: str, quote: str = "Meera carried a brass lamp", names: str = "") -> str:
    return f"SUMMARY:\n{summary}\nCITATIONS:\nP1 | {quote}\nNAMES: {names}\nEND"


def ask(reader: Reader, book: str | None = None) -> Any:
    return reader.ok("POST", "/companion/recap", json={"book_id": book})


def chats(sarvam: FakeSarvam) -> int:
    return len(sarvam.prompts)


def test_a_long_text_is_refused_with_its_number_of_sentences() -> None:
    passage = Passage(uuid.uuid4(), 1, "Meera carried a brass lamp to the river.", "text", "One")
    with pytest.raises(InvalidAnswer, match="SUMMARY has 6 sentences"):
        recap.check_recap(told("Meera carried a lamp. " * 6), [passage], "en")
    text, _, _ = recap.check_recap(told("Meera carried a lamp. " * 3), [passage], "en")
    assert text.count(".") == 3


def test_each_read_chapter_is_told_once_and_nothing_after_the_place(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    reader.read_to(book, "three mangoes")
    sarvam.chat = [tell, tell]
    story = ask(reader)
    assert [c["chapter"] for c in story["chapters"]] == [1, 2] and not story["more"]
    assert "Basava" not in "".join(sarvam.prompts) and "THREE" not in json.dumps(story)
    first = story["chapters"][0]["quotes"][0]
    assert first["quote"] == "Meera carried a brass lamp to the"
    assert ask(reader) == story and chats(sarvam) == 2  # The same story costs nothing more.
    reader.read_to(book, "twenty years at sea")
    sarvam.chat = [tell]
    assert [c["chapter"] for c in ask(reader, book)["chapters"]] == [1, 2, 3]
    assert chats(sarvam) == 3 and "Basava" in sarvam.prompts[-1]


def test_an_open_chapter_is_told_again_when_the_reader_goes_on(
    reader: Reader, sarvam: FakeSarvam, sql: Any
) -> None:
    pages = "\n\n".join(
        f"On day {n} Meera walked to the river and counted boats." for n in range(9)
    )
    book = reader.import_story(f"Title: The River\n\nCHAPTER ONE\n\n{pages}")
    for day in (4, 7):
        reader.read_to(book, f"On day {day}")
        sarvam.chat = [tell]
        story = ask(reader, book)
        assert f"day {day}" in sarvam.prompts[-1] and f"day {day + 1}" not in sarvam.prompts[-1]
        assert len(story["chapters"]) == 1
    # The text for the earlier page is gone.
    rows = sql("select last_seq from chapter_recaps where reader_id = %s", reader.id)
    assert len(rows) == 1


def test_a_long_chapter_is_told_in_pieces_and_never_cut(
    reader: Reader, sarvam: FakeSarvam, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(recap, "PART_CHARS", 700)
    pages = [f"On day {n} Meera walked to the river and counted the boats." for n in range(30)]
    book = reader.import_story("Title: The River\n\nCHAPTER ONE\n\n" + "\n\n".join(pages))
    reader.read_to(book, "On day 29")
    sarvam.chat = [tell] * 5
    story = ask(reader, book)
    assert len(story["chapters"]) == 1 and len(story["chapters"][0]["quotes"]) == chats(sarvam) > 1
    seen = "\n".join(sarvam.prompts)
    assert all(page in seen for page in pages)


def test_a_long_book_starts_with_the_newest_chapters(
    reader: Reader, sarvam: FakeSarvam, book: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(recap, "NEW_PARTS", 1)
    reader.read_to(book, "three mangoes")
    sarvam.chat = [tell, tell]
    first = ask(reader)
    assert [c["chapter"] for c in first["chapters"]] == [2] and first["more"]
    second = ask(reader)
    assert [c["chapter"] for c in second["chapters"]] == [1, 2] and not second["more"]


@pytest.mark.parametrize(
    "bad",
    [
        told("Meera carries a lamp.", "words that no page has", "Meera"),
        told("Basava carries a lamp to the temple.", names="Basava"),
        told("I carry a lamp to the old temple."),
        told("You noted that Meera carries a lamp.", names="Meera"),
        "Sorry, I cannot do that.",
    ],
)
def test_a_text_that_the_pages_do_not_prove_is_not_shown(
    reader: Reader, sarvam: FakeSarvam, book: str, bad: str
) -> None:
    sarvam.chat = [bad, bad]
    answer = reader.request("POST", "/companion/recap")
    assert (answer.status_code, answer.json()["error"]["code"]) == (503, "recap_unavailable")
    sarvam.chat = [bad, tell]  # The second try of one request can still be good.
    assert len(ask(reader)["chapters"]) == 1


def test_a_chapter_that_fails_three_times_rests_for_the_day(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    for _ in range(3):
        sarvam.chat = ["bad", "bad"]
        assert reader.request("POST", "/companion/recap").status_code == 503
    paid = chats(sarvam)
    assert reader.request("POST", "/companion/recap").status_code == 503
    assert chats(sarvam) == paid


def test_a_try_that_the_time_stopped_does_not_count(
    reader: Reader, sarvam: FakeSarvam, book: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    for _ in range(4):
        with monkeypatch.context() as patch:
            # The call begins, and then the time of the request ends.
            def late(_: str, patch: pytest.MonkeyPatch = patch) -> str:
                patch.setattr(CallLog, "seconds_left", lambda _: 0.0)
                return "bad"

            sarvam.chat = [late]
            assert reader.request("POST", "/companion/recap").status_code == 503
    sarvam.chat = [tell]
    assert len(ask(reader)["chapters"]) == 1


def test_a_used_up_budget_leaves_what_is_there(
    reader: Reader, sarvam: FakeSarvam, book: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    sarvam.chat = [tell]
    assert len(ask(reader)["chapters"]) == 1
    reader.read_to(book, "three mangoes")
    empty = Settings(_env_file=None, supabase_url=SUPABASE, daily_spend_limit_inr=0)
    monkeypatch.setattr(reader.client.app.state.sarvam, "settings", empty)
    story = ask(reader)
    assert [c["chapter"] for c in story["chapters"]] == [1] and story["more"]
    reader.ok("PATCH", "/companion/settings", json={"answer_language": "kn"})
    assert reader.request("POST", "/companion/recap").status_code == 429


def test_two_requests_at_once_pay_once(reader: Reader, sarvam: FakeSarvam, book: str) -> None:
    reader.read_to(book, "three mangoes")
    sarvam.chat = [tell, tell]
    with ThreadPoolExecutor(2) as pool:
        codes = [
            r.status_code
            for r in pool.map(lambda _: reader.request("POST", "/companion/recap"), range(2))
        ]
    assert 200 in codes and set(codes) <= {200, 503}
    assert len(ask(reader)["chapters"]) == 2 and chats(sarvam) == 2


def test_nothing_read_is_nothing_to_tell(reader: Reader, sarvam: FakeSarvam) -> None:
    assert reader.request("POST", "/companion/recap").status_code == 409
    book = reader.import_story()
    body = {"book_id": book}
    assert reader.request("POST", "/companion/recap", json=body).status_code == 409
    assert chats(sarvam) == 0


def test_a_stranger_gets_no_story_and_no_text_goes_past_the_page(
    reader: Reader, sarvam: FakeSarvam, book: str, new_reader: Callable[[], Reader],
    database_url: str,
) -> None:  # fmt: skip
    body = {"book_id": book}
    assert new_reader().request("POST", "/companion/recap", json=body).status_code == 404
    with psycopg.connect(database_url) as conn:
        conn.execute("set role authenticated")
        conn.execute("select set_config('request.jwt.claim.sub', %s, false)", (str(reader.id),))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "insert into chapter_recaps (reader_id, book_id, first_seq, last_seq, language,"
                " prompt_version) values (%s, %s, 1, 99, 'en', 'x')",
                (reader.id, book),
            )


def test_deleted_history_takes_the_story_along(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [tell]
    ask(reader)
    reader.ok("DELETE", "/history")
    assert sql("select 1 from chapter_recaps where reader_id = %s", reader.id) == []


@pytest.mark.parametrize(
    ("text", "way"),
    [
        ("Give me a summary", "recap"),
        ("summary", "recap"),
        ("Summary till where I have read", "recap"),
        ("/recap", "recap"),
        ("recap please", "recap"),
        ("Remind me what happened so far", "recap"),
        ("What happened so far?", "recap"),
        ("Summarize the story so far", "recap"),
        ("Can you tell me the story up to here?", "recap"),
        ("ಇಲ್ಲಿಯವರೆಗಿನ ಕಥೆ ಹೇಳಿ", "recap"),
        ("ಸಾರಾಂಶ ಕೊಡಿ", "recap"),
        ("ಇಲ್ಲಿಯವರೆಗೆ ಏನಾಯಿತು?", "recap"),
        ("अब तक की कहानी बताओ", "recap"),
        ("मुझे सारांश चाहिए", "recap"),
        ("अब तक क्या हुआ?", "recap"),
        ("This summary of her life is sad", "noted"),
        ("What happened to the lamp?", "answer"),
        ("The story so far makes me angry", "noted"),
        ("ಈ ಕಥೆ ನನಗೆ ಇಷ್ಟ", "noted"),
    ],
)
def test_the_wish_for_the_story_is_understood(text: str, way: str) -> None:
    assert choose_way(text) == way


def test_the_chat_tells_the_story_and_keeps_no_order(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    chat = chat_id()
    link(reader, chat)
    sarvam.chat = [tell]
    update(reader, chat, text="Give me a summary")
    assert telegram.text.startswith("The story so far in The Lamp of Hampi\n\n1. ")
    assert telegram.text.endswith("Written by AI. It can be wrong.")
    assert telegram.buttons["Continue reading"].endswith(f"/read/{book}")
    sarvam.transcript, sarvam.transcript_language = "Give me a summary", "en-IN"
    update(reader, chat, voice={"file_id": "f", "duration": 4, "mime_type": "audio/ogg"})
    assert "The story so far" in telegram.text and chats(sarvam) == 1
    kept = sql(
        "select 1 from reader_events where reader_id = %s and event_type in"
        " ('REFLECTION_RECORDED', 'VOICE_TRANSCRIBED', 'QUESTION_ASKED')",
        reader.id,
    )
    assert kept == []


def test_a_kannada_wish_gets_a_kannada_story(reader: Reader, sarvam: FakeSarvam, book: str) -> None:
    sarvam.chat = [lambda prompt: tell(prompt, "kn")]
    answer = send(reader, book, "ಸಾರಾಂಶ ಕೊಡಿ")
    assert answer["kind"] == "recap" and "ಇಲ್ಲಿಯವರೆಗಿನ ಕಥೆ" in answer["text"]
    assert answer["recap"]["chapters"][0]["text"] == SCRIPT["kn"]


def test_the_button_of_a_message_tells_the_story_of_its_book(
    reader: Reader, sarvam: FakeSarvam, telegram: FakeTelegram, book: str, sql: Any
) -> None:
    chat = chat_id()
    link(reader, chat)
    due(sql, reader)
    sarvam.chat = [brief()]
    run_tick(reader)
    button = telegram.buttons["Story so far"]
    # The reader finished this book since then, and reads another one.
    reader.read_to(book, "twenty years at sea")
    other = reader.import_story("Title: The River\n\nCHAPTER ONE\n\n" + "Boats came home. " * 20)
    reader.open(other)
    sarvam.chat = [tell] * 3
    press(reader, chat, button)
    assert "The Lamp of Hampi" in telegram.text and "\n\n3. " in telegram.text
    reader.ok("DELETE", f"/books/{book}")
    assert press(reader, chat, button) == 200 and "not found" in telegram.text.lower()
    assert press(reader, chat, f"/recap {uuid.uuid4()}") == 200
