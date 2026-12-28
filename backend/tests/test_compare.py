"""A comparison of two books: each with its own limit, its own places and the reader's own words."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx
import pytest
from conftest import FakeSarvam, Reader
from fastapi.testclient import TestClient
from test_links import OTHER_EDITION
from test_memory import correct, say
from test_memory_answers import DARK, ask
from test_saved_words import keep, note

# Another Meera, in a book that has nothing to do with the first one.
PROMISE = """Title: The Boat of Udupi
Author: Another Author
Language: English

CHAPTER ONE

Meera gave the boatman a promise that she would come back before the rain.

The boatman tied a red thread around the oar.

CHAPTER TWO

Nobody kept the promise, and the lighthouse stayed dark all winter.
"""
QUESTION = "How does this promise compare with what I wrote about the lamp?"
LAMP = "The lamp is a promise that she keeps."
BOAT = "Meera makes this promise too fast."


@pytest.fixture
def books(reader: Reader) -> tuple[str, str]:
    """The open book, and the one from before. The reader has read the first chapter of each."""
    boat, lamp = reader.import_story(PROMISE), reader.import_story()
    reader.read_to(boat, "red thread")
    reader.read_to(lamp, "only the parrot")
    return boat, lamp


def compare(
    reader: Reader, books: tuple[str, str], question: str = QUESTION, **more: Any
) -> list[dict[str, Any]]:
    body = {"question": question, "with_book": books[1], **more}
    result = reader.ok("POST", f"/books/{books[0]}/comparison", json=body)
    assert [side["book_id"] for side in result["sides"]] == list(books)
    return result["sides"]


def words(side: dict[str, Any]) -> list[str]:
    return [entry["text"] for entry in side["words"]]


def places(side: dict[str, Any]) -> str:
    return "\n".join(place["text"] for place in side["places"])


def test_the_two_books_and_the_words_of_the_reader_stand_apart(
    reader: Reader, sarvam: FakeSarvam, books: tuple[str, str]
) -> None:
    boat, lamp = books
    kept = keep(reader, highlight_id=note(reader, lamp, LAMP)).json()["id"]
    event = say(reader, BOAT, None, boat)
    say(reader, "I read best at night.")  # It belongs to no book.
    rule = {"event_type": "PREFERENCE_STATED", "preference": "in_own_words", "scope": "book"}
    body = {"statement": {**rule, "value": "Use short sentences."}, "book_id": lamp}
    reader.ok("POST", "/statements", json={**body, "idempotency_key": "a-wish-for-one-book"})
    here, there = compare(reader, books)
    assert (words(here), words(there)) == ([BOAT], [LAMP])
    assert "gave the boatman a promise" in places(here) and "lamp" not in places(here)
    assert "carried a brass lamp" in places(there) and "boatman" not in places(there)
    assert all(place["seq"] and place["chapter_title"] == "CHAPTER ONE" for place in here["places"])
    # The words lead to the note, and to the memory that the reader can change.
    [mine], [other] = here["words"], there["words"]
    assert (mine["memory_id"], mine["event_id"]) == (None, event)
    assert (other["memory_id"], other["type"], other["seq"]) == (kept, "ANNOTATION_CREATED", 2)
    assert other["note"].startswith("You noted: ") and LAMP in other["note"]
    assert not sarvam.chat and not reader.ok("GET", f"/books/{boat}/questions?chapter=1")


def test_each_book_has_its_own_limit(
    reader: Reader, sarvam: FakeSarvam, books: tuple[str, str]
) -> None:
    boat, lamp = books
    ending = "Who kept the promise, the lighthouse or the ferryman with the letter?"
    here, there = compare(reader, books, ending)
    assert "lighthouse" not in places(here) and here["places"]
    assert there["places"] == []
    before = there["up_to_seq"]
    reader.read_to(boat, "lighthouse stayed dark")
    here, there = compare(reader, books, ending)
    assert "lighthouse stayed dark" in places(here)
    assert (there["places"], there["up_to_seq"]) == ([], before)

    # "Only up to here" counts for the open book, also for what the reader wrote later.
    say(reader, "The lighthouse broke the promise.", None, boat)
    here, there = compare(reader, books, ending, up_to_seq=2)
    assert here["up_to_seq"] == 2 and "lighthouse" not in places(here) and words(here) == []
    assert there["up_to_seq"] == before
    assert words(compare(reader, books, ending)[0]) == ["The lighthouse broke the promise."]
    # A limit after the furthest page opens nothing.
    assert compare(reader, (lamp, boat), ending, up_to_seq=99)[0]["places"] == []


def test_a_side_without_evidence_says_so(
    reader: Reader, sarvam: FakeSarvam, books: tuple[str, str]
) -> None:
    note(reader, books[1], LAMP)
    sarvam.own = (
        "QUESTION: What did I say about the oar?\nTHING: the oar\nWHICH: all\nM1 | lamp | NO"
    )
    here, there = compare(reader, books, "Compare the oar in both books.")
    assert "around the oar" in places(here) and there["places"] == []
    assert (here["words"], there["words"]) == ([], [])
    unread = reader.import_story(OTHER_EDITION)
    _, there = compare(reader, (books[0], unread))
    assert (there["places"], there["words"], there["up_to_seq"]) == ([], [], 0)


def test_the_same_name_in_another_book_changes_no_ordinary_answer(
    reader: Reader, sarvam: FakeSarvam, books: tuple[str, str]
) -> None:
    boat, lamp = books
    keep(reader, event_id=say(reader, "Meera is afraid of the water.", None, boat))
    keep(reader, event_id=say(reader, "Meera is brave in the dark.", None, lamp))
    here, there = compare(reader, books, "Is Meera brave?")
    assert words(here) == ["Meera is afraid of the water."]
    assert words(there) == ["Meera is brave in the dark."]
    asked = len(sarvam.prompts)
    sarvam.chat = [DARK]
    ask(reader, lamp, "Why did Meera bring the lamp?")
    for prompt in sarvam.prompts[asked:]:
        assert "afraid of the water" not in prompt and "boatman" not in prompt


def test_a_corrected_deleted_or_withdrawn_note_is_gone_from_the_next_comparison(
    reader: Reader, books: tuple[str, str]
) -> None:
    boat, lamp = books
    kept = keep(reader, event_id=say(reader, LAMP, None, lamp)).json()["id"]
    assert words(compare(reader, books)[1]) == [LAMP]
    newer = correct(reader, kept, "The lamp is a warning.").json()["id"]
    [entry] = compare(reader, books)[1]["words"]
    assert (entry["text"], entry["memory_id"]) == ("The lamp is a warning.", newer)
    reader.ok("POST", f"/memories/{newer}/retraction")
    assert words(compare(reader, books)[1]) == []
    event = say(reader, BOAT, None, boat)
    assert words(compare(reader, books)[0]) == [BOAT]
    reader.ok("DELETE", f"/events/{event}")
    assert words(compare(reader, books)[0]) == []


def test_without_memory_the_words_of_the_reader_stay_out(
    reader: Reader, sarvam: FakeSarvam, books: tuple[str, str], app_client: TestClient
) -> None:
    note(reader, books[1], LAMP)
    settings = app_client.app.state.sarvam.settings  # type: ignore[attr-defined]
    reader.headers["x-mitro-memory"] = "off"
    here, there = compare(reader, books)
    assert (here["words"], there["words"]) == (None, None) and there["places"]
    del reader.headers["x-mitro-memory"]
    settings.memory_enabled = False
    try:
        assert compare(reader, books)[1]["words"] is None
    finally:
        settings.memory_enabled = True
    assert not sarvam.routed
    assert words(compare(reader, books)[1]) == [LAMP]


def test_a_request_that_cannot_be_right_is_refused(
    reader: Reader, sarvam: FakeSarvam, books: tuple[str, str], new_reader: Callable[[], Reader]
) -> None:
    def status(who: Reader, one: str, two: str, question: str = QUESTION) -> int:
        body = {"question": question, "with_book": two}
        return who.request("POST", f"/books/{one}/comparison", json=body).status_code

    assert status(reader, books[0], books[0]) == 422
    stranger = new_reader()
    mine = stranger.import_story()
    assert status(stranger, mine, books[1]) == 404
    assert status(stranger, books[1], mine) == 404
    # When a service fails, "nothing" would be false.
    note(reader, books[1], LAMP)
    sarvam.own = "I cannot say."
    assert status(reader, *books) == 503
    sarvam.own = None
    sarvam.fail = {"/translate": httpx.Response(500)}
    assert status(reader, *books, "ಈ ಮಾತು ಮತ್ತು ದೀಪ ಒಂದೇ ಏನು?") == 503
