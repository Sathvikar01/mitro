"""The small card with the meaning of one word."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx
import pytest
from conftest import FakeSarvam, Reader

GOOD = "WORD: ಪತ್ರ\nMEANING: ಯಾರಿಗಾದರೂ ಬರೆದು ಕಳುಹಿಸುವ ಸಂದೇಶ."


@pytest.fixture
def book(reader: Reader) -> str:
    return reader.import_story()


def tap(reader: Reader, book: str, words: str, language: str = "kn") -> httpx.Response:
    passage = next(p for p in reader.passages(book) if words in p["content"])
    start = passage["content"].index(words)
    body: dict[str, Any] = {
        "passage_id": passage["id"],
        "start_offset": start,
        "end_offset": start + len(words),
        "language": language,
    }
    return reader.request("POST", f"/books/{book}/words", json=body)


def test_a_word_gets_its_meaning_from_its_own_passage_only(
    reader: Reader, book: str, sarvam: FakeSarvam
) -> None:
    seen: list[str] = []
    sarvam.chat = [lambda user: seen.append(user) or GOOD]  # type: ignore[func-returns-value]
    reply = tap(reader, book, "letter")
    assert reply.status_code == 200, reply.text
    assert reply.json() == {
        "quote": "letter",
        "word": "ಪತ್ರ",
        "meaning": "ಯಾರಿಗಾದರೂ ಬರೆದು ಕಳುಹಿಸುವ ಸಂದೇಶ.",
        "language": "kn",
    }
    assert "<word>letter</word>" in seen[0]
    assert "green ink" in seen[0]
    assert "grandfather" not in seen[0]  # The end of the story.


def test_a_look_at_a_word_is_not_reading_history(
    reader: Reader, book: str, sarvam: FakeSarvam
) -> None:
    before = reader.ok("GET", "/history")
    sarvam.chat = [GOOD]
    assert tap(reader, book, "letter").status_code == 200
    assert reader.ok("GET", "/history") == before


@pytest.mark.parametrize(
    "bad",
    [
        "WORD: letter\nMEANING: A message that you send to someone.",  # Not Kannada.
        "ಪತ್ರ ಎಂದರೆ ಸಂದೇಶ",  # Not the two lines.
        "WORD: ಪತ್ರ\nMEANING: <b>ಯಾರಿಗಾದರೂ ಬರೆದು ಕಳುಹಿಸುವ ಸಂದೇಶ</b>",
    ],
)
def test_a_wrong_reply_gets_one_more_try(
    reader: Reader, book: str, sarvam: FakeSarvam, bad: str
) -> None:
    sarvam.chat = [bad, GOOD]
    assert tap(reader, book, "letter").json()["word"] == "ಪತ್ರ"
    sarvam.chat = [bad, bad]
    reply = tap(reader, book, "letter")
    assert reply.status_code == 503
    assert reply.json()["error"]["code"] == "answer_unavailable"


def test_a_sentence_is_not_a_word(reader: Reader, book: str) -> None:
    reply = tap(reader, book, "found a torn letter")
    assert reply.status_code == 422
    assert reply.json()["error"]["code"] == "not_a_word"


def test_another_reader_cannot_look_into_the_book(
    reader: Reader, new_reader: Callable[[], Reader], book: str
) -> None:
    passage = reader.passages(book)[0]
    body = {"passage_id": passage["id"], "start_offset": 0, "end_offset": 4, "language": "kn"}
    assert new_reader().request("POST", f"/books/{book}/words", json=body).status_code == 404
