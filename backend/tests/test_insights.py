"""Threads and changes of view: where they show, and how an answer knows what counts now."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import conftest
import pytest
from conftest import MINE_REPLY, STORY, FakeSarvam, Reader
from test_memory import say
from test_memory_answers import DARK, ask
from test_when import at

PROMISE = "The brass lamp is a promise."
THREAT = "The brass lamp is a threat."
REASON = "The earlier note calls the lamp a promise, and the later one a threat."


def remember(
    sql: Any, reader: Reader, book: str | None, words: str, days: float = 0, text: str = ""
) -> str:
    """A memory that a finished run made of these words, said so many days ago."""
    event = say(reader, words, None, book)
    if days:
        at(sql, event, days)
    text = text or f"Thinks: {words}"
    row = sql(
        "insert into memories (reader_id, kind, text, event_ids, book_id, embedding) values"
        " (%s, 'semantic', %s, array[%s::uuid], %s, %s::extensions.vector) returning id",
        reader.id, text, event, book, str(conftest._vector(text)),
    )[0]  # fmt: skip
    sql(
        "insert into memory_runs (reader_id, status, events, finished_at)"
        " values (%s, 'done', 1, now())",
        reader.id,
    )
    sql(
        "insert into memory_checkpoints (event_id, reader_id, run_id, memory_ids) select %s, %s,"
        " id, array[%s::uuid] from memory_runs where reader_id = %s order by started_at desc"
        " limit 1",
        event, reader.id, row["id"], reader.id,
    )  # fmt: skip
    return str(row["id"])


def connect(sql: Any, reader: Reader, kind: str, *memories: str, reason: str = REASON) -> str:
    """The link that a review writes."""
    review = sql(
        "insert into memory_reviews (reader_id, status) values (%s, 'done') returning id",
        reader.id,
    )[0]["id"]
    link = sql(
        "insert into memory_suggestions (reader_id, review_id, kind, reason)"
        " values (%s, %s, %s, %s) returning id",
        reader.id, review, kind, reason,
    )[0]["id"]  # fmt: skip
    for memory in memories:
        sql(
            "insert into memory_suggestion_sources (suggestion_id, memory_id, event_id, reader_id)"
            " select %s, id, unnest(event_ids), reader_id from memories where id = %s",
            link, memory,
        )  # fmt: skip
    return str(link)


def insights(reader: Reader) -> list[dict[str, Any]]:
    return reader.ok("GET", "/insights")


def ids(pages: list[dict[str, Any]]) -> list[str]:
    return [page["memory_id"] for page in pages]


@pytest.fixture
def book(reader: Reader) -> str:
    book = reader.import_story()
    reader.read_to(book, "brass lamp")
    return book


@pytest.fixture
def change(reader: Reader, book: str, sql: Any) -> dict[str, str]:
    past = remember(sql, reader, book, PROMISE, 9)
    now = remember(sql, reader, book, THREAT, 1)
    return {"past": past, "now": now, "id": connect(sql, reader, "conflict", now, past)}


def test_a_change_has_both_sides_in_order_with_the_exact_words(
    reader: Reader, book: str, change: dict[str, str]
) -> None:
    (one,) = insights(reader)
    assert (one["id"], one["kind"], one["reason"]) == (change["id"], "change", REASON)
    assert (one["seen"], one["across_books"]) == (False, False)
    assert ids(one["pages"]) == [change["past"], change["now"]]
    page = one["pages"][0]
    assert set(page) == {
        "memory_id", "text", "words", "said_at", "book_id", "book_title", "seq", "chapter_title",
    }  # fmt: skip
    assert (page["words"], page["book_id"]) == (PROMISE, book)
    assert page["book_title"] == "The Lamp of Hampi"


def test_a_thread_can_join_books_and_a_duplicate_is_never_shown(
    reader: Reader, book: str, sql: Any
) -> None:
    other = reader.import_story(STORY.replace("Hampi", "Badami").replace("parrot", "crow"))
    reader.open(other)
    one = remember(sql, reader, book, PROMISE, 3)
    two = remember(sql, reader, other, "Here too a lamp is a promise.", 2)
    three = remember(sql, reader, book, "The lamp is a promise, I said.", 1)
    connect(sql, reader, "duplicate", one, three)
    thread = connect(sql, reader, "repeat", two, one)
    (shown,) = insights(reader)
    assert (shown["id"], shown["kind"], shown["across_books"]) == (thread, "thread", True)
    assert ids(shown["pages"]) == [one, two]


def test_seen_and_dismissed(reader: Reader, change: dict[str, str], sql: Any) -> None:
    assert reader.request("POST", "/insights/seen", json={"ids": [change["id"]]}).status_code == 204
    assert insights(reader)[0]["seen"] is True
    path = f"/insights/{change['id']}/dismissal"
    assert [reader.request("POST", path).status_code for _ in range(2)] == [204, 204]
    assert insights(reader) == []
    # It stays in the database, so that the same memories are not linked again.
    kept = sql("select dismissed_at from memory_suggestions where id = %s", change["id"])
    assert kept[0]["dismissed_at"] is not None


def test_another_reader_sees_and_changes_nothing(
    new_reader: Callable[[], Reader], reader: Reader, change: dict[str, str]
) -> None:
    stranger = new_reader()
    assert insights(stranger) == []
    path = f"/insights/{change['id']}/dismissal"
    assert stranger.request("POST", path).status_code == 404
    stranger.ok("POST", "/insights/seen", json={"ids": [change["id"]]})
    assert insights(reader)[0]["seen"] is False


def test_a_link_goes_with_a_memory_that_is_not_in_use_and_with_a_deleted_statement(
    reader: Reader, change: dict[str, str], sql: Any
) -> None:
    reader.ok("POST", f"/memories/{change['past']}/retraction")
    assert insights(reader) == []
    reader.ok("POST", f"/memories/{change['past']}/restoration")
    assert ids(insights(reader)[0]["pages"]) == [change["past"], change["now"]]
    event = sql("select event_ids[1] as id from memories where id = %s", change["past"])[0]["id"]
    reader.ok("DELETE", f"/events/{event}")
    assert insights(reader) == []
    assert sql("select 1 from memory_suggestions where id = %s", change["id"]) == []


def test_a_page_after_the_furthest_place_hides_the_link(
    reader: Reader, book: str, change: dict[str, str], sql: Any
) -> None:
    place(sql, book, change["now"], 9)
    assert insights(reader) == []
    reader.read_to(book, "He was her grandfather")
    assert len(insights(reader)) == 1


def place(sql: Any, book: str, memory: str, seq: int) -> None:
    """The words behind the memory are about this passage."""
    sql("alter table reader_events disable trigger user")
    sql(
        "update reader_events set passage_id = (select id from passages where book_id = %s"
        " and seq = %s) where event_id = (select event_ids[1] from memories where id = %s)",
        book, seq, memory,
    )  # fmt: skip
    sql("alter table reader_events enable trigger user")


def test_an_old_view_said_again_ends_the_change(
    reader: Reader, book: str, change: dict[str, str], sql: Any
) -> None:
    again = say(reader, "No, it is a promise after all.", None, book)
    sql(
        "insert into memory_support (memory_id, event_id, reader_id) values (%s, %s, %s)",
        change["past"], again, reader.id,
    )  # fmt: skip
    assert insights(reader) == []


# Answers --------------------------------------------------------------------------------------


def test_the_newer_view_stands_in_for_the_older_one(
    reader: Reader, sarvam: FakeSarvam, book: str, change: dict[str, str]
) -> None:
    sarvam.chat, sarvam.pick = [DARK], "M1"
    answer = ask(reader, book)
    assert THREAT in sarvam.prompts[-1] and PROMISE not in sarvam.prompts[-1]
    (note,) = answer["memories"]
    assert note["memory_id"] == change["now"]
    assert (note["earlier"]["memory_id"], note["earlier"]["words"]) == (change["past"], PROMISE)
    assert note["thread"] is None
    # It is read again each time, so a dismissal also counts for the old answer.
    assert reader.ok("GET", "/history")["questions"][0]["memories"] == answer["memories"]
    reader.ok("POST", f"/insights/{change['id']}/dismissal")
    assert reader.ok("GET", "/history")["questions"][0]["memories"][0]["earlier"] is None
    sarvam.chat = [DARK]
    ask(reader, book)
    assert THREAT in sarvam.prompts[-1] and PROMISE in sarvam.prompts[-1]


def test_two_changes_lead_to_the_last_view_and_a_duplicate_to_the_last_words(
    reader: Reader, sarvam: FakeSarvam, book: str, change: dict[str, str], sql: Any
) -> None:
    plain = remember(sql, reader, book, "The brass lamp is only a lamp.", 0.5)
    same = remember(sql, reader, book, "A brass lamp, and no more than that.", 0.2)
    connect(sql, reader, "conflict", change["now"], plain)
    connect(sql, reader, "duplicate", plain, same)
    sarvam.chat, sarvam.pick = [DARK], "M1"
    answer = ask(reader, book)
    assert sarvam.prompts[-1].count("<note ") == 1
    assert [m["memory_id"] for m in answer["memories"]] == [same]


def test_an_old_answer_gets_the_thread_that_was_found_later(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    other = reader.import_story(STORY.replace("Hampi", "Badami").replace("parrot", "crow"))
    reader.open(other)
    one = remember(sql, reader, book, PROMISE, 3)
    two = remember(sql, reader, other, "A lamp keeps a promise in this book too.", 2)
    sarvam.chat, sarvam.pick = [DARK], "M1"
    assert ask(reader, book)["memories"][0]["thread"] is None
    link = connect(sql, reader, "repeat", one, two, reason="Both see a lamp as a promise.")
    (note,) = reader.ok("GET", "/history")["questions"][0]["memories"]
    assert note["thread"]["id"] == link
    assert note["thread"]["reason"] == "Both see a lamp as a promise."
    assert ids(note["thread"]["pages"]) == [two]
    # The words of the other book are beside the answer, and never in the call.
    assert "in this book too" not in sarvam.prompts[-1]


def test_only_up_to_here_knows_nothing_of_a_later_change(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    past = remember(sql, reader, book, PROMISE)
    reader.read_to(book, "He was her grandfather")
    now = remember(sql, reader, book, THREAT)
    connect(sql, reader, "conflict", past, now)
    connect(sql, reader, "repeat", past, now, reason="Both are about the brass lamp.")
    sarvam.chat, sarvam.pick = [DARK, DARK], "M1"
    (note,) = ask(reader, book, up_to_seq=2)["memories"]
    assert THREAT not in sarvam.prompts[-1]
    assert (note["memory_id"], note["earlier"], note["thread"]) == (past, None, None)
    (saved,) = reader.ok("GET", "/history")["questions"][0]["memories"]
    assert (saved["earlier"], saved["thread"]) == (None, None)
    (note,) = ask(reader, book)["memories"]
    assert (note["memory_id"], note["earlier"]["memory_id"]) == (now, past)


def test_a_session_without_memory_gets_nothing(
    reader: Reader, sarvam: FakeSarvam, book: str, change: dict[str, str]
) -> None:
    session = str(uuid.uuid4())
    body = {"session_id": session, "without_memory": True}
    reader.ok("POST", f"/books/{book}/sessions", json=body)
    sarvam.chat, sarvam.pick = [DARK], "M1"
    assert ask(reader, book, session_id=session)["memories"] == []


@pytest.mark.parametrize(
    ("question", "shown"),
    [
        ("What do I think of the lamp now?", [THREAT]),
        ("What did I think of the lamp at first?", [PROMISE]),
        ("What did I say about the lamp?", [PROMISE, THREAT]),
        ("What did I think of the lamp at first, and what do I think now?", [PROMISE, THREAT]),
    ],
)
def test_the_present_and_the_past_view_are_told_apart(
    reader: Reader,
    sarvam: FakeSarvam,
    book: str,
    change: dict[str, str],
    question: str,
    shown: list[str],
) -> None:
    sarvam.own = f"{MINE_REPLY}\nM1 | a lamp | YES\nM2 | a lamp | YES"
    assert [m["text"] for m in ask(reader, book, question)["memories"]] == shown


def test_the_present_view_comes_also_when_only_the_old_one_was_chosen(
    reader: Reader, sarvam: FakeSarvam, book: str, change: dict[str, str]
) -> None:
    sarvam.own = f"{MINE_REPLY}\nM1 | a lamp | YES\nM2 | a lamp | NO"
    answer = ask(reader, book, "What do I think of the lamp now?")
    assert [m["text"] for m in answer["memories"]] == [THREAT]
