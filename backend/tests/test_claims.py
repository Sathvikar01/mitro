"""A sentence about the book reaches the reader only when the passages that they read show it."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from conftest import FakeSarvam, Reader, reply
from test_answers import select
from test_companion import brief, make, part
from test_recap import told

from mitro.ai.claims import sentences
from mitro.ai.validation import NOT_IN_TEXT_ANSWER
from mitro.ai.verdicts import read

LAMP = 'P1 | "Meera carried a brass lamp to the old temple"'
TRUE = "Meera carries a brass lamp."
LEAK = "She dies in the final chapter."


@pytest.fixture
def book(reader: Reader) -> str:
    book = reader.import_story()
    reader.read_to(book, "brass lamp")
    return book


def saved(sql: Any, reader: Reader) -> str:
    rows = sql("select payload from reader_events where reader_id = %s", reader.id)
    return json.dumps([row["payload"] for row in rows], ensure_ascii=False)


def test_an_ending_without_a_name_is_not_shown_spoken_or_saved(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [reply(f"{TRUE} {LEAK}", LAMP)]
    sarvam.claims = LEAK
    answer = reader.ask(book, "What does she carry?", answer_language="en").json()
    assert (answer["status"], answer["answer"], answer["attempts"]) == ("answered", TRUE, 1)
    reader.request("POST", f"/explanations/{answer['explanation_event_id']}/audio")
    assert "dies" not in sarvam.calls("/text-to-speech")[-1]["text"]
    assert "dies" not in saved(sql, reader)
    # The check saw the question and the same passages, and nothing after the place of the reader.
    (proof,) = sarvam.proofs
    assert "What does she carry?" in proof
    assert "Meera carried a brass lamp" in proof
    assert "green ink" not in proof


def test_a_false_start_is_written_again_and_not_taught(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    false = "Yes, she stole the lamp."
    sarvam.chat = [reply(f"{false} {TRUE}", LAMP), reply(TRUE, LAMP)]
    sarvam.claims = false
    answer = reader.ask(book, "Why did she steal the lamp?", answer_language="en").json()
    assert (answer["answer"], answer["attempts"]) == (TRUE, 2)
    correction = sarvam.calls("/v2/chat/completions")[2]["messages"][-1]["content"]
    assert "stole" not in correction


def test_the_last_try_loses_only_what_has_no_proof(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    false = "Yes, she stole the lamp."
    sarvam.chat = [reply(f"{false} {TRUE}", LAMP)] * 2
    sarvam.claims = false
    answer = reader.ask(book, "Why did she steal the lamp?", answer_language="en").json()
    assert (answer["status"], answer["answer"]) == ("answered", TRUE)


@pytest.mark.parametrize(
    ("language", "leak"),
    [("en", LEAK), ("kn", "ಕೊನೆಯಲ್ಲಿ ಅವಳು ಸಾಯುತ್ತಾಳೆ."), ("hi", "आखिर में वह मर जाती है।")],
)
def test_an_answer_without_any_proof_says_only_that(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any, language: str, leak: str
) -> None:
    sarvam.chat = [reply(leak, LAMP)] * 2
    sarvam.claims = leak
    answer = reader.ask(book, "What does she carry?", answer_language=language).json()
    assert (answer["status"], answer["answer"]) == ("not_in_text", NOT_IN_TEXT_ANSWER[language])
    assert answer["citations"] == []
    assert leak not in saved(sql, reader)


def test_no_answer_goes_out_without_the_check(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [reply(f"{TRUE} {LEAK}", LAMP)]
    sarvam.claims = httpx.Response(400, json={})
    answer = reader.ask(book, "What does she carry?", answer_language="en")
    assert (answer.status_code, answer.json()["error"]["code"]) == (503, "answer_unavailable")
    assert "dies" not in saved(sql, reader)


def test_only_the_button_translate_has_no_check(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    sarvam.chat = [reply(f"{TRUE} {LEAK}", LAMP)]
    sarvam.claims = LEAK
    question = "Why does she carry it? Explain in English please"
    selections = [select(reader.read_to(book, "brass lamp"), "carried a brass lamp")]
    answer = reader.ask(book, question, selections=selections, answer_language="en").json()
    assert "dies" not in answer["answer"]
    assert len(sarvam.proofs) == 1


@pytest.mark.parametrize(
    ("lines", "verdicts"),
    [
        ("S1 | a | b | TEXT\nS2 | a | b | NO", {0: "TEXT", 1: "NO"}),
        ("X1 | a | b | TEXT\nX2 | a | b | NO", {0: "TEXT", 1: "NO"}),  # The X of the example.
        ("X1 | a | b | TEXT\nS1 | a | b | NO", {0: "NO"}),
        ("S1 | a | b | TEXT\nS1 | a | b | NO", {0: None}),
        ("S1 | there is no TEXT\nS2 | a | NOT", {}),
        ("**S1** | a | b | **TEXT**.\nS3 | a | b | NO", {0: "TEXT"}),
    ],
)
def test_a_verdict_stands_alone_at_the_end(lines: str, verdicts: dict[int, str | None]) -> None:
    assert read(lines, "S", 2, ("TEXT", "WORD", "NONE", "VIEW", "NO")) == verdicts


def test_a_briefing_and_a_recap_are_checked_too(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    reader.read_to(book, "green ink")
    scene = "Meera finds a torn letter under the lamp."
    sarvam.claims = LEAK
    sarvam.chat = [brief(f"{scene} {LEAK}"), brief(scene)]
    assert part(make(reader), "scene")["text"] == scene
    short = "Meera carries it."
    sarvam.chat = [told(f"Meera carries a lamp. {LEAK}"), told(short), told(short), told(short)]
    recap = reader.ok("POST", "/companion/recap", json={"book_id": book})
    assert "dies" not in json.dumps(recap)
    assert "Meera carries it." in json.dumps(recap)


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("She opened it. “Who is there?” he said. Mr. Bennet left!", 4),
        ("ಅವಳು ಬಂದಳು. ಅವನು ಹೋದ.", 2),
        ("वह गया। शायद वह डरा हुआ है।\n\nफिर?", 3),
        ("One sentence without an end", 1),
    ],
)
def test_the_sentences_together_are_the_text(text: str, number: int) -> None:
    assert "".join(sentences(text)) == text
    assert len(sentences(text)) == number
