"""How one thought of the reader changed: whose words, their date, and what was a mistake."""

from __future__ import annotations

from typing import Any

import pytest
from conftest import FakeSarvam, Reader
from test_memory import SUPPORT, block, correct, memories, say
from test_saved_words import keep, note

FIRST = "I think the ferryman is lying."
SECOND = "Now I think the ferryman is only afraid."


@pytest.fixture
def book(reader: Reader) -> str:
    book = reader.import_story()
    reader.read_to(book, "brass lamp")
    return book


def learn(reader: Reader, sarvam: FakeSarvam, memory: str, words: str, action: str = "ADD") -> str:
    sarvam.chat = [block(memory, action=action, quote=words)]
    assert reader.ok("POST", "/memories/consolidation")["accepted"] == 1
    return memories(reader)[0]["id"]


def versions(reader: Reader, memory_id: str, **limit: Any) -> list[dict[str, Any]]:
    return reader.ok("GET", f"/memories/{memory_id}/versions", params=limit)


def said(version: dict[str, Any]) -> list[str]:
    return [e["words"] for e in version["words"]]


def later(sql: Any, reader: Reader, days: int) -> None:
    """The next words come some days after everything that is there now."""
    for table, columns in (
        ("reader_events", ("created_at",)),
        ("memories", ("created_at", "updated_at")),
    ):
        changes = ", ".join(f"{c} = {c} - interval '{days} days'" for c in columns)
        sql(f"alter table {table} disable trigger user")
        sql(f"update {table} set {changes} where reader_id = %s", reader.id)
        sql(f"alter table {table} enable trigger user")


def test_three_versions_show_the_words_and_not_only_the_last_sentence(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    note(reader, book, FIRST)
    first = learn_from_note(reader, sarvam, "Thinks that the ferryman lies.", FIRST)
    later(sql, reader, 5)
    say(reader, SECOND, None, book)
    second = learn(reader, sarvam, "Thinks that the ferryman is afraid.", SECOND, "UPDATE M1")
    later(sql, reader, 5)
    third = correct(reader, second, "The ferryman is ashamed.").json()["id"]

    made = versions(reader, third)
    assert [v["id"] for v in made] == [first, second, third]
    assert [v["change"] for v in made] == ["first", "changed", "corrected"]
    assert [said(v)[-1] for v in made] == [FIRST, SECOND, "The ferryman is ashamed."]
    assert made[0]["words"][-1]["chapter_title"] == "CHAPTER ONE"
    days = [v["words"][-1]["created_at"][:10] for v in made]
    assert days == sorted(days) and len(set(days)) == 3
    # The second sentence was a mistake of Mitro. Only the reader's own words of that day stay.
    assert [v["mistaken"] for v in made] == [False, True, False]
    understood = [v["understood"] for v in made]
    assert understood == ["Thinks that the ferryman lies.", None, None]
    # Each version of the line gives the same line.
    assert [v["id"] for v in versions(reader, first)] == [first, second, third]


def learn_from_note(reader: Reader, sarvam: FakeSarvam, memory: str, words: str) -> str:
    """A highlight and its note have the same time, so the note can be the first or the second."""
    sarvam.chat = [
        lambda prompt: block(
            memory,
            quote=words,
            events="E1" if prompt.index(words) < prompt.index('"E2"') else "E2",
        )
    ]
    assert reader.ok("POST", "/memories/consolidation")["accepted"] == 1
    return memories(reader)[0]["id"]


def test_the_day_of_the_words_is_not_the_day_of_the_run(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    say(reader, FIRST, None, book)
    later(sql, reader, 9)  # The run failed for nine days.
    (version,) = versions(reader, learn(reader, sarvam, "Thinks the ferryman lies.", FIRST))
    assert version["words"][0]["created_at"][:10] < version["processed_at"][:10]


def test_a_limit_hides_the_later_versions_and_their_number(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    here = reader.read_to(book, "brass lamp")["seq"]
    say(reader, FIRST, None, book)
    first = learn(reader, sarvam, "Thinks that the ferryman lies.", FIRST)
    reader.read_to(book, "twenty years at sea")
    say(reader, SECOND, None, book)
    second = learn(reader, sarvam, "Thinks that the ferryman is afraid.", SECOND, "UPDATE M1")
    fixed = correct(reader, second, "The ferryman is her grandfather.").json()["id"]
    assert len(versions(reader, fixed)) == 3
    limit = {"here": book, "up_to_seq": here}
    (only,) = versions(reader, fixed, **limit)
    assert (only["id"], only["change"], said(only)) == (first, "first", [FIRST])
    assert "grandfather" not in repr(only) and "afraid" not in repr(only)
    # The list of the open book follows the same limit.
    say(reader, "The lamp is a small brave thing.", None, book)
    assert reader.ok("GET", "/memories", params=limit) == [
        m for m in reader.ok("GET", "/memories") if m["id"] == first
    ]


def test_the_list_of_the_open_book_hides_later_words_that_support_a_thought(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    here = reader.read_to(book, "brass lamp")["seq"]
    say(reader, FIRST, None, book)
    first = learn(reader, sarvam, "Thinks that the ferryman lies.", FIRST)
    reader.read_to(book, "twenty years at sea")
    more = say(reader, "He really lies: he is her grandfather.", None, book)
    sql(SUPPORT, first, more, reader.id)
    [whole] = reader.ok("GET", "/memories")
    assert whole["evidence"][0]["words"] == FIRST and len(whole["evidence"]) == 2
    limit = {"here": book, "up_to_seq": here}
    [page] = reader.ok("GET", "/memories", params=limit)
    assert [e["words"] for e in page["evidence"]] == [FIRST]
    assert reader.ok("GET", "/memories", params={**limit, "q": "grandfather"}) == []
    assert len(reader.ok("GET", "/memories", params={"q": "grandfather"})) == 1


def test_a_hidden_correction_does_not_show_the_mistake(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    here = reader.read_to(book, "brass lamp")["seq"]
    say(reader, FIRST, None, book)
    first = learn(reader, sarvam, "Thinks that the parrot lies.", FIRST)
    reader.read_to(book, "twenty years at sea")
    correct(reader, first, "I meant her grandfather.")
    (only,) = versions(reader, first, here=book, up_to_seq=here)
    assert (only["understood"], only["mistaken"], said(only)) == (None, False, [FIRST])


def test_words_that_the_reader_kept_are_no_correction(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    event = say(reader, FIRST, None, book)
    learn(reader, sarvam, "Thinks that the ferryman lies.", FIRST)
    kept = keep(reader, event_id=event).json()["id"]
    first, second = versions(reader, kept)
    assert (first["mistaken"], second["change"], second["understood"]) == (False, "kept", None)
    assert said(first) == said(second) == [FIRST]


def test_deleted_words_do_not_come_back(
    reader: Reader, sarvam: FakeSarvam, book: str, new_reader: Any
) -> None:
    event = say(reader, FIRST, None, book)
    learn(reader, sarvam, "Thinks that the ferryman lies.", FIRST)
    say(reader, SECOND, None, book)
    second = learn(reader, sarvam, "Thinks that the ferryman is afraid.", SECOND, "UPDATE M1")
    assert new_reader().request("GET", f"/memories/{second}/versions").status_code == 404
    reader.ok("DELETE", f"/events/{event}")
    for memory in memories(reader, None):
        assert "lying" not in repr(versions(reader, memory["id"]))
