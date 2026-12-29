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
    prefer,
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


@pytest.mark.parametrize(
    ("words", "made_up"),
    [
        (QUIET, "Finds the street near the lamp too quiet."),
        ("This street is too quiet for me.", "Finds the street near the lamp too quiet."),
        ("It is too quiet on the street.", "Finds the street near the lamp too quiet."),
        ("The street is too quiet after all.", "Now finds it too quiet."),
    ],
)
def test_the_model_cannot_name_the_memory_for_the_reader(
    reader: Reader, sarvam: FakeSarvam, book: str, words: str, made_up: str
) -> None:
    sarvam.chat = [block()]
    read_session(reader, book, PROMISE)
    sarvam.chat = [update(made_up, words)]
    read_session(reader, book, words)
    assert set(texts(reader)) == {KEPT, made_up}


@pytest.mark.parametrize(
    "words", ["Ab diya mujhe khatra lagta hai.", "It is a threat to me now.", "ದೀಪ ನನಗೆ ಬೆದರಿಕೆ."]
)
def test_the_sentence_of_the_model_counts_when_the_words_cannot_be_compared(
    reader: Reader, sarvam: FakeSarvam, book: str, words: str
) -> None:
    sarvam.chat = [block()]
    read_session(reader, book, PROMISE)
    sarvam.chat = [update(SEES_THREAT, words)]
    read_session(reader, book, words)
    assert texts(reader) == [SEES_THREAT]


def test_a_remark_in_the_evidence_does_not_make_a_memory_newer(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    sarvam.chat = [block()]
    read_session(reader, book, PROMISE)
    say(reader, THREAT, None, book)
    session = reader.open(book)
    again = "The lamp is a promise again."
    say(reader, again, session, book)
    say(reader, QUIET, None, book)
    sarvam.chat = [with_quote(update(SEES_THREAT, "The lamp is a threat"), QUIET)]
    catch_up(reader)
    assert texts(reader) == [SEES_THREAT]
    sarvam.chat = [update("Now sees the lamp as a promise.", again)]
    reader.ok("POST", f"/sessions/{session}/end")
    assert texts(reader) == ["Now sees the lamp as a promise."]


def test_a_wish_closes_only_with_its_own_words(reader: Reader, sarvam: FakeSarvam) -> None:
    short, examples, long = (
        "Please keep your answers short.",
        "Please include examples.",
        "Please keep your answers long.",
    )
    prefer(reader, short)
    sarvam.chat = ["NONE"]
    catch_up(reader)
    prefer(reader, examples)
    prefer(reader, long)
    reply = block(examples, action="UPDATE M1", kind="preference", quote=examples)
    sarvam.chat = [with_quote(reply, long)]
    catch_up(reader)
    assert {short, examples} <= set(texts(reader, None))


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


def test_the_same_language_twice_survives_one_deletion(reader: Reader) -> None:
    first = language(reader, "hi")
    catch_up(reader)
    language(reader, "hi")
    catch_up(reader)
    reader.ok("DELETE", f"/events/{first}")
    catch_up(reader)
    assert texts(reader, None) == [HINDI]


@pytest.mark.parametrize("apart", [False, True])
@pytest.mark.parametrize("ended", ["corrected", "stopped", "forgotten"])
@pytest.mark.parametrize("choices", [("hi", "kn"), ("hi", "hi"), ("hi", "kn", "hi")])
def test_no_language_comes_back_when_the_reader_ended_the_last_one(
    reader: Reader, ended: str, choices: tuple[str, ...], apart: bool
) -> None:
    events = []
    for value in choices:
        events.append(language(reader, value))
        if apart:
            catch_up(reader)
    catch_up(reader)
    (memory,) = memories(reader)
    if ended == "corrected":
        assert correct(reader, memory["id"], "Please answer in Tamil.").is_success
    elif ended == "stopped":
        assert reader.request("POST", f"/memories/{memory['id']}/retraction").is_success
    else:
        assert reader.request("DELETE", f"/memories/{memory['id']}").is_success
    for event in reversed(events[1:]):
        reader.ok("DELETE", f"/events/{event}")
        catch_up(reader)
        assert not {HINDI, KANNADA} & set(texts(reader))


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


@pytest.mark.parametrize("verdict", ["BACK", "OTHER", "KEEPS", None])
def test_i_was_wrong_about_something_that_no_memory_names_is_asked(
    reader: Reader, sarvam: FakeSarvam, book: str, verdict: str | None
) -> None:
    """The words cannot tell "the lamp" for the glow from "the street" for the lamp."""
    sarvam.chat = [block()]
    read_session(reader, book, PROMISE)
    words = "I was wrong about the street. The street is too quiet after all."
    view = "Now finds the street too quiet."
    sarvam.chat = [update(view, words)]
    sarvam.back = f"D1 | the lamp | the street | another thing | {verdict}" if verdict else "?"
    read_session(reader, book, words)
    if verdict is None:  # No answer that can be read: the run fails, and the words stay unread.
        assert texts(reader) == [KEPT]
        return
    assert set(texts(reader)) == ({view} if verdict == "BACK" else {KEPT, view})


@pytest.mark.parametrize(
    ("words", "made"),
    [
        ("The street outside Wali's house is quiet.", "Finds the street near the lamp too quiet."),
        ("The street outside Nanna's house is quiet.", "Finds the street near the lamp too quiet."),
        ("It is too quiet near River Road.", "Finds the street near the lamp too quiet."),
        ("It is too quiet on the other street.", "Finds the lamp too quiet."),
        ("It is a very quiet street.", "Finds the street near the lamp too quiet."),
        ("The lamp is bright. This street is too quiet.", "Finds the lamp too quiet."),
        ("I was wrong. River Road is too quiet after all.", "Now finds it too quiet."),
    ],
)
def test_a_named_place_does_not_close_the_lamp(
    reader: Reader, sarvam: FakeSarvam, book: str, words: str, made: str
) -> None:
    sarvam.chat = [block()]
    read_session(reader, book, PROMISE)
    sarvam.chat = [update(made, words.split(". ")[-1])]
    read_session(reader, book, words)
    assert set(texts(reader)) == {KEPT, made}


@pytest.mark.parametrize("how", ["forget", "stop", "correct"])
def test_an_older_choice_of_an_open_session_stays_ended(
    reader: Reader, book: str, how: str
) -> None:
    session = reader.open(book)
    language(reader, "hi", session)
    last = language(reader, "kn")
    catch_up(reader)
    [memory] = memories(reader)
    path = f"/memories/{memory['id']}"
    if how == "forget":
        reader.ok("DELETE", path)
    elif how == "stop":
        reader.ok("POST", f"{path}/retraction")
    else:
        assert correct(reader, memory["id"], "Please answer in Tamil.").is_success
    reader.ok("DELETE", f"/events/{last}")
    reader.ok("POST", f"/sessions/{session}/end")
    catch_up(reader)
    assert HINDI not in texts(reader)


@pytest.mark.parametrize("still_open", [True, False])
def test_the_choice_between_two_equal_ones_is_not_lost(
    reader: Reader, book: str, still_open: bool
) -> None:
    language(reader, "hi")
    catch_up(reader)
    session = reader.open(book) if still_open else None
    language(reader, "kn", session)
    last = language(reader, "hi")
    catch_up(reader)
    assert texts(reader) == [HINDI]
    reader.ok("DELETE", f"/events/{last}")
    catch_up(reader)
    if session:
        reader.ok("POST", f"/sessions/{session}/end")
        catch_up(reader)
    assert texts(reader) == [KANNADA]
