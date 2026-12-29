"""Only the reader's own words about a memory, newer than it, can close it. Found by a review."""

from __future__ import annotations

import uuid
from typing import Any

import psycopg
import pytest

from tests.conftest import FakeSarvam, Reader
from tests.test_deletion import World, owner  # noqa: F401
from tests.test_integrity import FINDS_QUIET, KEPT, QUIET, SEES_THREAT, THREAT, fate, update
from tests.test_isolation import as_role
from tests.test_memory import (
    PROMISE,
    block,
    catch_up,
    correct,
    memories,
    read_session,
    say,
    texts,
)
from tests.test_privacy_rules import quiet_session

HINDI, KANNADA = "Chose answers in Hindi.", "Chose answers in Kannada."


@pytest.fixture
def book(reader: Reader) -> str:
    return reader.import_story()


def with_quote(reply: str, words: str) -> str:
    return reply.replace("MEMORY:", f"QUOTE E2: {words}\nMEMORY:")


def language(reader: Reader, value: str, session: str | None = None) -> str:
    statement = {
        "event_type": "PREFERENCE_STATED",
        "preference": "answer_language",
        "value": value,
    }
    body = {"statement": statement, "session_id": session, "idempotency_key": uuid.uuid4().hex}
    return reader.ok("POST", "/statements", json=body)["event_id"]


def test_a_newer_remark_lends_no_time_to_older_words(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    session = reader.open(book)
    say(reader, THREAT, session, book)
    say(reader, PROMISE, None, book)
    sarvam.chat = [block()]
    catch_up(reader)
    say(reader, QUIET, session, book)
    sarvam.chat = [with_quote(update(SEES_THREAT, "The lamp is a threat"), QUIET)]
    reader.ok("POST", f"/sessions/{session}/end")
    assert texts(reader) == [KEPT]


def test_the_model_cannot_name_the_memory_for_the_reader(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    sarvam.chat = [block()]
    read_session(reader, book, PROMISE)
    made_up = "Finds the street near the lamp too quiet."
    sarvam.chat = [update(made_up, QUIET)]
    read_session(reader, book, QUIET)
    assert set(texts(reader)) == {KEPT, made_up}


def test_a_reply_that_ends_twice_loses_no_proposal(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [block() + "\n" + block(FINDS_QUIET, events="E2", quote=QUIET)]
    _, second = read_session(reader, book, PROMISE, QUIET)
    assert set(texts(reader)) == {KEPT, FINDS_QUIET} and fate(sql, second) == "memory"


def test_a_question_does_not_hold_a_memory_closed(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [block()]
    read_session(reader, book, PROMISE)
    threat = say(reader, THREAT, None, book)
    asked = "Why is the lamp a threat?"
    sarvam.chat = ["STATUS: not_in_text\nANSWER:\nThe passages do not say it.\nEND"]
    assert reader.ask(book, asked, answer_language="en").is_success
    sarvam.chat = [with_quote(update(SEES_THREAT, "The lamp is a threat"), asked)]
    catch_up(reader)
    assert texts(reader) == [SEES_THREAT]
    (closed,) = sql("select closed_event_ids::text[] as ids from memories where closed_by = 'run'"
                    " and reader_id = %s", reader.id)  # fmt: skip
    assert closed["ids"] == [threat]
    reader.ok("DELETE", f"/events/{threat}")
    sarvam.chat = ["NONE"]
    catch_up(reader)
    assert texts(reader) == [KEPT]


def test_the_database_lets_no_question_hold_a_memory_closed(
    owner: psycopg.Connection,  # noqa: F811
) -> None:
    world = World(owner)
    chain = world.add({world.said()})
    newer, asked = world.said(), world.said("QUESTION_ASKED")
    world.update(chain, {newer, asked})
    world.delete({newer})
    row = owner.execute("select status from memories where id = %s", (chain[0].id,)).fetchone()
    assert row == ("active",)


@pytest.mark.parametrize("together", [True, False])
def test_an_earlier_language_comes_back_after_a_deletion(
    reader: Reader, sql: Any, together: bool
) -> None:
    first = language(reader, "hi")
    if not together:
        catch_up(reader)
    second = language(reader, "kn")
    catch_up(reader)
    assert texts(reader) == [KANNADA]
    reader.ok("DELETE", f"/events/{second}")
    catch_up(reader)
    assert texts(reader) == [HINDI] and fate(sql, first) == "memory"
    assert catch_up(reader)["outcome"] == "idle"


def test_an_older_language_of_an_open_session_comes_back_too(reader: Reader, book: str) -> None:
    session = reader.open(book)
    language(reader, "hi", session)
    second = language(reader, "kn")
    catch_up(reader)
    reader.ok("POST", f"/sessions/{session}/end")
    catch_up(reader)
    assert texts(reader, None) == [KANNADA]
    reader.ok("DELETE", f"/events/{second}")
    catch_up(reader)
    assert texts(reader, None) == [HINDI]


@pytest.mark.parametrize("ended", ["corrected", "stopped"])
def test_no_language_comes_back_when_the_reader_ended_the_last_one(
    reader: Reader, ended: str
) -> None:
    language(reader, "hi")
    second = language(reader, "kn")
    catch_up(reader)
    (memory,) = memories(reader)
    if ended == "corrected":
        assert correct(reader, memory["id"], "Please answer in Tamil.").is_success
    else:
        assert reader.request("POST", f"/memories/{memory['id']}/retraction").is_success
    reader.ok("DELETE", f"/events/{second}")
    catch_up(reader)
    assert HINDI not in texts(reader)


def test_a_private_language_choice_hides_no_other_choice(
    reader: Reader, book: str, sql: Any
) -> None:
    chosen = language(reader, "hi")
    language(reader, "kn", quiet_session(reader, book))
    catch_up(reader)
    assert texts(reader, None) == [HINDI] and fate(sql, chosen) == "memory"


def test_a_checkpoint_cannot_move_to_a_private_statement(
    owner: psycopg.Connection,  # noqa: F811
) -> None:
    world = World(owner)
    said = world.said()
    world.add({said})
    private = owner.execute(
        "insert into reader_events (reader_id, event_type, author, payload, idempotency_key,"
        " without_memory) values (%s, 'REFLECTION_RECORDED', 'reader', '{\"text\": \"quiet\"}',"
        " gen_random_uuid()::text, true) returning event_id",
        (world.reader,),
    ).fetchone()
    assert private is not None
    with pytest.raises(psycopg.errors.CheckViolation):
        owner.execute(
            "update memory_checkpoints set event_id = %s where event_id = %s", (private[0], said)
        )


def test_a_waiting_statement_names_no_run_of_another_reader(
    owner: psycopg.Connection,  # noqa: F811
) -> None:
    mine, other = World(owner), World(owner)
    said = mine.said()
    run = owner.execute(
        "insert into memory_runs (reader_id, prompt_version, events) values (%s, 'dream_v3', 1)"
        " returning id",
        (other.reader,),
    ).fetchone()
    assert run is not None
    as_role(owner, "memory_writer", mine.reader)
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="not of this reader"):
        owner.execute(
            "insert into memory_waiting (reader_id, event_id, run_id, reason)"
            " values (%s, %s, %s, 'bad_layout')",
            (mine.reader, said, run[0]),
        )
