"""A reading session that Mitro keeps out of the memory, now and in every later run."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from conftest import FakeSarvam, Reader
from test_memory import block, correct, memories, prefer, say
from test_memory_answers import ASKED, DARK, MINE, NOTE, ask, remember, status_of

SECRET = "The lamp reminds me of my divorce."


@pytest.fixture
def book(reader: Reader) -> str:
    book = reader.import_story()
    reader.read_to(book, "brass lamp")
    return book


def quiet(reader: Reader, book: str) -> str:
    session = str(uuid.uuid4())
    body = {"session_id": session, "without_memory": True}
    reader.ok("POST", f"/books/{book}/sessions", json=body)
    return session


def end(reader: Reader, session: str) -> None:
    reader.ok("POST", f"/sessions/{session}/end")


def highlight(reader: Reader, book: str, session: str | None, note: str | None) -> str:
    passage = next(p for p in reader.passages(book) if "brass lamp" in p["content"])
    body = {"id": str(uuid.uuid4()), "passage_id": passage["id"], "session_id": session}
    body |= {"start_offset": 0, "end_offset": 26, "note": note}
    return reader.ok("POST", f"/books/{book}/highlights", json=body)["id"]


def marked(sql: Any, reader: Reader) -> set[str]:
    rows = sql(
        "select event_type from reader_events where reader_id = %s and without_memory", reader.id
    )
    return {row["event_type"] for row in rows}


def test_nothing_of_the_session_is_learned_or_shown_later(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    session = quiet(reader, book)
    say(reader, SECRET, session, book)
    highlight(reader, book, session, "My secret note about the lamp.")
    sarvam.chat = [DARK]
    ask(reader, book, "Why does the lamp hurt so much?", session_id=session)
    calls = len(sarvam.requests)
    end(reader, session)
    assert reader.ok("POST", "/memories/consolidation")["events"] == 0
    assert (len(sarvam.requests), memories(reader)) == (calls, [])
    assert marked(sql, reader) >= {
        "REFLECTION_RECORDED",
        "ANNOTATION_CREATED",
        "PASSAGE_HIGHLIGHTED",
        "QUESTION_ASKED",
    }

    # The next session has memory again. It learns its own words, and not those from before.
    later = reader.open(book)
    assert status_of(ask(reader, book, MINE, session_id=later)) == ("not_in_text", [])
    say(reader, "The lamp is a small brave thing.", None, book)
    sarvam.chat = [block(ASKED, quote="The lamp is a small brave thing.")]
    assert reader.ok("POST", "/memories/consolidation")["accepted"] == 1
    assert "divorce" not in sarvam.prompts[-1] and "secret" not in sarvam.prompts[-1]
    answer = ask(reader, book, MINE)
    assert status_of(answer) == ("from_memory", ["You noted: “The lamp is a small brave thing.”"])
    assert "divorce" not in sarvam.routed[-1] and "hurt" not in sarvam.routed[-1]


def test_an_answer_uses_the_book_and_nothing_about_the_reader(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    kept = remember(reader, sarvam, book, "Why did Meera bring that brass lamp?", ASKED)
    prefer(reader, "Please keep the answers short.")
    sarvam.chat = ["NONE"]
    reader.ok("POST", "/memories/consolidation")
    session = quiet(reader, book)
    sarvam.chat, sarvam.pick = [DARK], "M1"
    answer = ask(reader, book, session_id=session)
    assert (answer["status"], answer["memories"], len(answer["citations"])) == ("answered", [], 1)
    assert "<note " not in sarvam.prompts[-1] and "<wish>" not in sarvam.prompts[-1]
    looked = len(sarvam.routed)
    sarvam.chat = [DARK]
    assert ask(reader, book, MINE, session_id=session)["memories"] == []
    assert len(sarvam.routed) == looked
    ending = ask(reader, book, "How does the book end?", session_id=session)
    assert ending["status"] == "declined_spoiler"
    # What was kept before stays as it was, and works again after the session.
    end(reader, session)
    assert kept["id"] in {m["id"] for m in memories(reader)}
    sarvam.chat, sarvam.pick = [DARK], "M1"
    assert NOTE in [m["note"] for m in ask(reader, book)["memories"]]


def test_a_retry_and_a_second_device_keep_their_own_choice(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    session = quiet(reader, book)
    key = uuid.uuid4().hex
    body = {
        "statement": {"event_type": "REFLECTION_RECORDED", "text": SECRET},
        "session_id": session,
        "book_id": book,
        "idempotency_key": key,
    }
    first = reader.ok("POST", "/statements", json=body)["event_id"]
    # The start of the session is sent again, and the other device opens the book with memory.
    again = {"session_id": session, "without_memory": False}
    kept = reader.ok("POST", f"/books/{book}/sessions", json=again)["session"]
    assert kept["without_memory"] is True
    other = reader.open(book)
    assert reader.ok("POST", "/statements", json=body)["event_id"] == first
    say(reader, "Said on the first device, after its session was closed.", session, book)
    say(reader, "Said on the other device.", other, book)
    rows = sql(
        "select payload ->> 'text' as text from reader_events where reader_id = %s"
        " and event_type = 'REFLECTION_RECORDED' and not without_memory",
        reader.id,
    )
    assert [row["text"] for row in rows] == ["Said on the other device."]


def test_the_page_can_say_it_without_a_session(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    """The session did not start, or the reader deleted it in another window."""
    remembered = remember(reader, sarvam, book, "Why did Meera bring that brass lamp?", ASKED)
    headers = dict(reader.headers)
    reader.headers["x-mitro-memory"] = "off"
    say(reader, SECRET, str(uuid.uuid4()), book)
    assert marked(sql, reader) == {"REFLECTION_RECORDED"}
    # The reader changes a memory on purpose. That is not the session talking.
    assert correct(reader, remembered["id"], "I asked who made the lamp.").is_success
    reader.headers = headers
    say(reader, "With memory again.", None, book)
    assert marked(sql, reader) == {"REFLECTION_RECORDED"}
    assert "I asked who made the lamp." in {m["text"] for m in memories(reader)}


def test_the_words_do_not_put_a_memory_to_rest(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    remember(reader, sarvam, book, "The lamp feels like a promise.", "Sees the lamp as a promise.")
    session = quiet(reader, book)
    say(reader, "The lamp is no promise at all, it is a warning.", session, book)
    end(reader, session)
    sarvam.chat, sarvam.pick = [DARK], "M1"
    assert len(ask(reader, book)["memories"]) == 1


def test_the_history_shows_the_choice(reader: Reader, book: str) -> None:
    session = quiet(reader, book)
    say(reader, SECRET, session, book)
    history = reader.ok("GET", "/history")
    assert {s["id"]: s["without_memory"] for s in history["sessions"]}[session] is True
    assert SECRET in [r["payload"]["text"] for r in history["reflections"]]
