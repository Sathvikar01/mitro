"""A sentence about the reader is saved only when it says what the reader said."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from conftest import FakeSarvam, Reader
from test_memory import PROMISE, block, catch_up, prefer, read_session, reasons, texts

from mitro.memory import gate


@pytest.fixture
def book(reader: Reader) -> str:
    return reader.import_story()


def test_the_opposite_of_the_words_is_not_saved(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [block("Sees the lamp as a warning.")]
    sarvam.meaning = "D1 | sees a promise | sees a warning | the opposite | CHANGED"
    read_session(reader, book, PROMISE)
    assert texts(reader) == []
    assert reasons(sql, reader) == ["changed_meaning"]
    # The whole words of the reader go to the check, with the reader as the subject.
    assert f"<words>{PROMISE}</words>" in sarvam.meanings[0]
    assert "<sentence>The reader sees the lamp as a warning.</sentence>" in sarvam.meanings[0]
    # The words themselves stay, and the run does not read them again.
    assert PROMISE in reader.request("GET", "/history").text
    assert catch_up(reader)["outcome"] == "idle"


def test_only_the_fair_sentences_of_a_run_are_saved(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [
        "\n".join(
            block(text, events=ref, quote=quote).removesuffix("\nEND")
            for text, ref, quote in (
                ("Sees the lamp as a promise.", "E1", "The lamp feels like a promise"),
                ("Finds the brother wonderful.", "E2", "what a wonderful brother"),
                ("Thinks that the street is empty.", "E3", "The street is so empty"),
            )
        )
    ]
    # No verdict, or two for one sentence, is not a yes.
    sarvam.meaning = "D1 | a | a | nothing | FAIR\nD3 | a | a | b | CHANGED\nD3 | a | a | b | FAIR"
    read_session(reader, book, PROMISE, "Oh, what a wonderful brother.", "The street is so empty.")
    assert texts(reader) == ["Sees the lamp as a promise."]
    assert reasons(sql, reader) == ["unclear_meaning", "unclear_meaning"]


def test_nothing_is_saved_without_the_check(reader: Reader, sarvam: FakeSarvam, book: str) -> None:
    sarvam.chat = [block()]
    sarvam.meaning = httpx.Response(400, json={})
    read_session(reader, book, PROMISE)
    assert texts(reader) == []
    sarvam.chat, sarvam.meaning = [block()], None
    assert catch_up(reader)["accepted"] == 1  # The words were not marked as read.


def test_the_exact_words_of_a_wish_need_no_check(reader: Reader, sarvam: FakeSarvam) -> None:
    sarvam.chat = ["NONE"]
    prefer(reader, "Short answers, please.")
    catch_up(reader)
    assert texts(reader) == ["Short answers, please."]
    assert sarvam.meanings == []


@pytest.mark.parametrize(
    ("text", "question", "fair"),
    [
        ("Thinks that the captain hates the boy.", "Why is the captain so cruel?", False),
        ("Asked why the captain is so cruel.", "Why is the captain so cruel?", True),
        ("Is unsure why the captain is cruel.", "Why is the captain so cruel?", True),
        ("Wonders if she lied.", "ಅವಳು ಸುಳ್ಳು ಹೇಳಿದಳಾ?", True),
        ("Thinks that she lied.", "ಅವಳು ಸುಳ್ಳು ಹೇಳಿದಳಾ?", False),
        ("Thinks that she lied.", "I think she lied, am I right?", True),
        ("Thinks that he is afraid.", "मुझे लगता है वह डरा हुआ है, सही?", True),
    ],
)
def test_a_question_is_not_a_belief(text: str, question: str, fair: bool) -> None:
    if fair:
        gate.check_asked(text, [question])
    else:
        with pytest.raises(gate.Rejected, match="question_as_belief"):
            gate.check_asked(text, [question])
