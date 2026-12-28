"""Links that the reader makes between two pages of the Journal."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from conftest import STORY, FakeSarvam, Reader
from test_memory import block, correct, say
from test_memory_answers import DARK, ask
from test_pins import wish
from test_saved_words import keep, note

HERE = "The old lamp feels like a promise that somebody has to keep."
THERE = "The old letter feels like a promise that somebody has to keep."
AWAY = "Trains at night make me happy."
OTHER_EDITION = STORY.replace("green ink.", "green ink, as in every edition after the first.")


def two_books(reader: Reader) -> tuple[str, str]:
    """Two files with the same title. The reader has read a part of each."""
    books = reader.import_story(), reader.import_story(OTHER_EDITION)
    for book in books:
        reader.read_to(book, "brass lamp")
    return books


@pytest.fixture
def books(reader: Reader) -> tuple[str, str]:
    return two_books(reader)


def page(reader: Reader, book: str, words: str) -> str:
    """The reader keeps the words of a note. This page has a source place in the book."""
    return keep(reader, highlight_id=note(reader, book, words)).json()["id"]


def connect(
    reader: Reader, one: str, two: str, relation: str = "same", name: str | None = None
) -> httpx.Response:
    body = {"one": one, "two": two, "relation": relation, "name": name}
    return reader.request("POST", "/memory-links", json=body)


def links(reader: Reader) -> list[dict[str, Any]]:
    return reader.ok("GET", "/memory-links")


def ends(link: dict[str, Any]) -> set[str]:
    return {link["one"]["id"], link["two"]["id"]}


def near(reader: Reader, memory: str) -> list[str]:
    return [m["id"] for m in reader.ok("GET", f"/memories/{memory}/near")]


def status(sql: Any, memory: str) -> str:
    return sql("select status from memories where id = %s", memory)[0]["status"]


def test_the_reader_links_two_pages_of_books_with_the_same_title(
    reader: Reader, books: tuple[str, str]
) -> None:
    one, two = page(reader, books[0], HERE), page(reader, books[1], AWAY)
    assert links(reader) == []
    made = connect(reader, one, two, "own", "  Both wait for a night  ").json()["id"]
    [link] = links(reader)
    assert (link["id"], link["relation"], link["name"]) == (made, "own", "Both wait for a night")
    assert ends(link) == {one, two}
    # Each end is the whole page, so the site can open its own source.
    shown = {link[end]["book_id"]: link[end] for end in ("one", "two")}
    assert set(shown) == set(books)
    for book, words in zip(books, (HERE, AWAY), strict=True):
        assert shown[book]["text"] == words
        assert shown[book]["evidence"][0]["seq"] == 2

    # The same pair from the other side is the same link with another name.
    assert connect(reader, two, one, "different").json()["id"] == made
    [link] = links(reader)
    assert (link["relation"], link["name"]) == ("different", None)

    assert reader.request("DELETE", f"/memory-links/{made}").status_code == 204
    assert links(reader) == []
    assert reader.request("DELETE", f"/memory-links/{made}").status_code == 404
    assert {m["id"] for m in reader.ok("GET", "/memories")} == {one, two}


def test_a_pair_that_cannot_be_linked_is_refused(
    reader: Reader, sarvam: FakeSarvam, books: tuple[str, str]
) -> None:
    one, two = page(reader, books[0], HERE), page(reader, books[1], THERE)
    rule = wish(reader, sarvam, "Answer in short sentences.")
    for other, relation, code in (
        (one, "same", 422),
        (rule, "same", 422),
        (str(uuid.uuid4()), "same", 404),
        (two, "own", 422),
        (two, "friends", 422),
    ):
        assert connect(reader, one, other, relation).status_code == code
    assert connect(reader, one, two, "own", "x" * 61).status_code == 422
    assert connect(reader, one, two, "own", "   ").status_code == 422
    assert links(reader) == []


def test_a_hint_never_becomes_a_link_and_a_hidden_one_stays_away(
    reader: Reader, books: tuple[str, str]
) -> None:
    one, two = page(reader, books[0], HERE), page(reader, books[1], THERE)
    far, same_book = page(reader, books[1], AWAY), page(reader, books[0], THERE + " Again.")
    assert near(reader, one) == [two]
    assert far not in near(reader, one) and same_book not in near(reader, one)
    assert links(reader) == []

    body = {"one": two, "two": one}
    for _ in range(2):
        assert reader.request("PUT", "/memory-links/hidden", json=body).status_code == 204
    assert near(reader, one) == []
    assert one not in near(reader, two)
    # The reader can still link the two. A link that is there is no hint, and removing it hides it.
    made = connect(reader, one, two).json()["id"]
    assert near(reader, one) == []
    reader.request("DELETE", f"/memory-links/{made}")
    assert near(reader, one) == []


def test_a_correction_of_the_reader_keeps_the_link_and_the_hidden_hint(
    reader: Reader, books: tuple[str, str]
) -> None:
    one, two = page(reader, books[0], HERE), page(reader, books[1], THERE)
    third = page(reader, books[1], THERE + " Always.")
    made = connect(reader, one, two, "own", "A promise").json()["id"]
    reader.ok("PUT", "/memory-links/hidden", json={"one": one, "two": third})
    newer = correct(reader, one, HERE + " Or not.").json()["id"]
    [link] = links(reader)
    assert (link["id"], link["name"], ends(link)) == (made, "A promise", {newer, two})
    assert near(reader, newer) == []
    newest = correct(reader, two, "The letter is only a letter.").json()["id"]
    [link] = links(reader)
    assert ends(link) == {newer, newest}
    assert connect(reader, one, two).status_code == 409


def test_a_newer_version_from_a_run_does_not_take_the_link(
    reader: Reader, sarvam: FakeSarvam, books: tuple[str, str]
) -> None:
    """The reader linked the older words. Only they can say if the new ones still fit."""
    say(reader, HERE, None, books[0])
    sarvam.chat = [block("Sees the lamp as a promise.", quote=HERE)]
    assert reader.ok("POST", "/memories/consolidation")["accepted"] == 1
    [one] = [m["id"] for m in reader.ok("GET", "/memories")]
    two = page(reader, books[1], AWAY)
    connect(reader, one, two)
    changed = "Now the old lamp only feels heavy."
    say(reader, changed, None, books[0])
    sarvam.chat = [block("Finds the lamp heavy.", action="UPDATE M1", quote=changed)]
    assert reader.ok("POST", "/memories/consolidation")["accepted"] == 1
    assert links(reader) == []
    [newer] = [m["id"] for m in reader.ok("GET", f"/memories?part=pages&book_id={books[0]}")]
    assert newer != one and connect(reader, newer, two).status_code == 201
    [link] = links(reader)
    assert ends(link) == {newer, two}


def test_a_link_goes_away_when_one_page_cannot_be_shown(
    reader: Reader, books: tuple[str, str], sql: Any
) -> None:
    one, two = page(reader, books[0], HERE), page(reader, books[1], THERE)
    connect(reader, one, two)
    unlinked = page(reader, books[1], THERE + " Always.")
    assert near(reader, one) == [unlinked]

    # The place of the note is after the furthest page of its book.
    sql(
        "update reading_progress set current_seq = 1, furthest_seq = 1 where book_id = %s", books[1]
    )
    assert links(reader) == [] and near(reader, one) == []
    assert connect(reader, one, unlinked).status_code == 409
    sql("update reading_progress set completed_at = now() where book_id = %s", books[1])
    assert len(links(reader)) == 1 and near(reader, one) == [unlinked]

    reader.ok("POST", f"/memories/{two}/retraction")
    assert links(reader) == []
    assert status(sql, one) == "active"


def test_deleting_a_book_or_a_page_deletes_only_its_links(
    reader: Reader, books: tuple[str, str], sql: Any
) -> None:
    one, two = page(reader, books[0], HERE), page(reader, books[1], THERE)
    third = page(reader, books[0], AWAY)
    connect(reader, one, two)
    connect(reader, one, third)
    reader.ok("DELETE", f"/books/{books[1]}")
    [link] = links(reader)
    assert ends(link) == {one, third}
    reader.ok("DELETE", f"/memories/{third}")
    assert links(reader) == []
    assert status(sql, one) == "active"
    assert not sql("select 1 from memory_links where reader_id = %s", reader.id)


def test_a_stranger_cannot_see_or_use_the_pages(
    reader: Reader, books: tuple[str, str], new_reader: Callable[[], Reader]
) -> None:
    one, two = page(reader, books[0], HERE), page(reader, books[1], THERE)
    made = connect(reader, one, two).json()["id"]
    stranger = new_reader()
    mine = page(stranger, two_books(stranger)[0], HERE)
    assert links(stranger) == [] and near(stranger, mine) == []
    assert connect(stranger, mine, one).status_code == 404
    hidden = {"one": mine, "two": one}
    assert stranger.request("PUT", "/memory-links/hidden", json=hidden).status_code == 404
    assert stranger.request("GET", f"/memories/{one}/near").status_code == 404
    assert stranger.request("DELETE", f"/memory-links/{made}").status_code == 404
    assert len(links(reader)) == 1


def test_a_link_does_not_bring_the_words_of_another_book_into_an_answer(
    reader: Reader, sarvam: FakeSarvam, books: tuple[str, str]
) -> None:
    one, two = page(reader, books[0], HERE), page(reader, books[1], AWAY)
    connect(reader, one, two, "own", "Zanzibar")
    say(reader, "I like the lamp.", None, books[0])
    sarvam.chat = [DARK]
    ask(reader, books[0], "What does the old lamp promise?")
    assert sarvam.prompts
    for prompt in sarvam.prompts:
        assert AWAY not in prompt and "Zanzibar" not in prompt
