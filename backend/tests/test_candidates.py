"""What becomes of each statement and each proposal: its exact words, its tries and its end."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
import psycopg
import pytest

from tests import integrity_lab as lab
from tests.conftest import FakeSarvam, Reader
from tests.integrity_lab import Claim, scripted_model
from tests.test_isolation import as_role
from tests.test_memory import (
    PROMISE,
    WARNING,
    block,
    catch_up,
    correct,
    memories,
    prefer,
    read_session,
    say,
    texts,
)

BAD = "The poison is here."
IDEAS = {f"The {word} worries me a lot.": f"Finds the {word} worrying." for word in lab.MANY}
MODEL = scripted_model({words: Claim(words, memory) for words, memory in IDEAS.items()})
SPANS = (
    "select s.memory_id::text as memory, s.event_id::text as event, s.start_at, s.end_at, s.quote,"
    " coalesce(e.payload ->> 'text', e.payload ->> 'value') as words from memory_spans s"
    " join reader_events e using (event_id) where s.reader_id = %s order by s.created_at_order"
).replace("s.created_at_order", "e.created_at, s.start_at")
WAITING = (
    "select event_id::text as event, attempts, exhausted, reason, unresolved from memory_waiting"
    " where reader_id = %s order by attempts desc"
)


@pytest.fixture
def book(reader: Reader) -> str:
    return reader.import_story()


def broken(prompt: str) -> str:
    """A model that cannot answer in the layout when it sees one statement."""
    return "I am sorry." if BAD in prompt else MODEL(prompt)


def later(sql: Any, reader: Reader) -> None:
    """The pause after three failed runs is over."""
    sql(
        "update memory_runs set started_at = started_at - interval '7 hours' where reader_id = %s",
        reader.id,
    )


def come_back(reader: Reader, sarvam: FakeSarvam, sql: Any, model: Any, times: int) -> None:
    for _ in range(times):
        later(sql, reader)
        sarvam.chat = [model] * 12
        catch_up(reader)
    sarvam.chat = []


def checked(sql: Any, reader: Reader) -> list[dict[str, Any]]:
    """The spans of a reader. Python must find each one at the same place as the database did."""
    rows = sql(SPANS, reader.id)
    for row in rows:
        assert row["words"][row["start_at"] : row["end_at"]] == row["quote"]
    return rows


# The exact words -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("words", "copied", "quote"),
    [
        (f"Hm. {PROMISE}", "the lamp feels like a promise", "The lamp feels like a promise"),
        # The model drops the marks. The place is that of the words of the reader.
        ("🪔🪔 “The lamp,” he says; it waits.", "The lamp he says it waits", None),
        ("ಹೌದು 🪔. ದೀಪ ಒಂದು ಭರವಸೆ ಅನಿಸುತ್ತದೆ.", "ದೀಪ ಒಂದು ಭರವಸೆ ಅನಿಸುತ್ತದೆ", "ದೀಪ ಒಂದು ಭರವಸೆ ಅನಿಸುತ್ತದೆ"),
        ("हाँ। दीया मुझे वादा लगता है।", "दीया मुझे वादा लगता है", "दीया मुझे वादा लगता है"),
    ],
    ids=["en", "marks", "kn", "hi"],
)  # fmt: skip
def test_a_memory_names_the_place_of_its_words(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any, words: str, copied: str, quote: str
) -> None:
    sarvam.chat = [block(quote=copied)]
    (event,) = read_session(reader, book, words)
    (span,) = checked(sql, reader)
    assert (span["event"], span["memory"]) == (event, memories(reader)[0]["id"])
    assert span["quote"] == (quote or "The lamp,” he says; it waits")


def test_each_version_and_each_repetition_keeps_its_words(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [block()]
    (first,) = read_session(reader, book, PROMISE)
    again = "Again: the lamp feels like a promise to me."
    sarvam.chat = [block(action="SAME M1", quote="the lamp feels like a promise to me")]
    (second,) = read_session(reader, book, again)
    old = memories(reader)[0]["id"]
    assert [(s["event"], s["memory"]) for s in checked(sql, reader)] == [
        (first, old), (second, old)
    ]  # fmt: skip
    sarvam.chat = [WARNING]
    (third,) = read_session(reader, book, "The lamp feels like a warning now.")
    new = memories(reader)[0]["id"]
    assert [s["event"] for s in checked(sql, reader) if s["memory"] == new] == [
        first, second, third
    ]  # fmt: skip
    mine = "The lamp is only a lamp."
    assert correct(reader, new, mine).is_success
    newest = memories(reader)[0]["id"]
    assert mine in [s["quote"] for s in checked(sql, reader) if s["memory"] == newest]
    wish = prefer(reader, "Short answers, please.")
    sarvam.chat = ["NONE"]
    catch_up(reader)
    assert [s["quote"] for s in checked(sql, reader) if s["event"] == wish] == [
        "Short answers, please."
    ]
    # A deletion of a statement leaves nothing of its words.
    reader.ok("DELETE", f"/events/{first}")
    assert first not in [s["event"] for s in checked(sql, reader)]


SPAN = (
    "insert into memory_spans (memory_id, event_id, reader_id, start_at, end_at, quote)"
    " values (%(memory)s, %(event)s, %(reader)s, %(start)s, %(end)s, %(quote)s)"
)


@pytest.mark.parametrize("role", ["memory_writer", "postgres"])
def test_the_database_refuses_words_that_are_not_there(
    reader: Reader,
    new_reader: Callable[[], Reader],
    sarvam: FakeSarvam,
    book: str,
    database_url: str,
    role: str,
) -> None:
    sarvam.chat = [block()]
    (event,) = read_session(reader, book, PROMISE)
    other = say(reader, "The lamp is in the hall.", None, book)
    quiet = str(uuid.uuid4())
    reader.ok("POST", f"/books/{book}/sessions", json={"session_id": quiet, "without_memory": True})
    private = say(reader, "The lamp is a secret.", quiet, book)
    stranger = new_reader()
    foreign = say(stranger, "The lamp is not yours.")
    good = {"memory": memories(reader)[0]["id"], "event": event, "reader": reader.id}
    good |= {"start": 0, "end": 8, "quote": "The lamp"}
    bad: list[dict[str, Any]] = [
        {"start": 1, "end": 9},
        {"quote": "The lump"},
        {"end": 9},
        {"start": -1, "end": 7},
        {"start": 900, "end": 908},
        {"event": other},
        {"event": private},
        {"event": foreign},
        {"reader": stranger.id},
    ]
    with psycopg.connect(database_url) as conn:
        with conn.transaction(force_rollback=True):
            as_role(conn, role, uuid.UUID(str(reader.id)))
            assert conn.execute(SPAN, good).rowcount == 1  # type: ignore[arg-type]
        for change in bad:
            with pytest.raises(psycopg.Error), conn.transaction(force_rollback=True):
                as_role(conn, role, uuid.UUID(str(reader.id)))
                conn.execute(SPAN, good | change)  # type: ignore[arg-type]
        with pytest.raises(psycopg.Error), conn.transaction(force_rollback=True):
            as_role(conn, role, uuid.UUID(str(reader.id)))
            conn.execute("update memory_spans set start_at = 1, end_at = 9")


# Tries ------------------------------------------------------------------------------------------


def test_one_bad_statement_ends_as_exhausted_and_holds_nobody(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    said = list(IDEAS)[:8]
    ids = read_session(reader, book, *said[:3], BAD, *said[3:])
    come_back(reader, sarvam, sql, broken, times=8)
    assert set(texts(reader)) == {IDEAS[words] for words in said}
    (row,) = sql(WAITING, reader.id)
    assert (row["event"], row["attempts"], row["exhausted"]) == (ids[3], 3, True)
    assert row["reason"] == "bad_layout"
    read = sql(
        "select event_id::text as id from memory_checkpoints where reader_id = %s", reader.id
    )
    assert {r["id"] for r in read} == set(ids) - {ids[3]}  # It never looks finished.
    before = len(sarvam.requests)
    come_back(reader, sarvam, sql, broken, times=3)
    assert len(sarvam.requests) == before  # And no more is paid for it.
    # Without its row it is tried again, for example with a better prompt.
    sql("delete from memory_waiting where reader_id = %s", reader.id)
    come_back(reader, sarvam, sql, lambda _: block("Fears the poison.", quote=BAD), times=1)
    assert "Fears the poison." in texts(reader)
    assert sql(WAITING, reader.id) == []


@pytest.mark.parametrize("status", [402, 429, 503])
def test_a_service_that_is_down_uses_no_try(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any, status: int
) -> None:
    words = next(iter(IDEAS))
    sarvam.fail["/v2/chat/completions"] = httpx.Response(
        status, json={}, headers={"retry-after": "0"}
    )
    read_session(reader, book, words)
    come_back(reader, sarvam, sql, MODEL, times=4)
    assert sql(WAITING, reader.id) == []
    sarvam.fail.clear()
    come_back(reader, sarvam, sql, MODEL, times=1)
    assert texts(reader) == [IDEAS[words]]


def test_a_reply_that_is_cut_two_times_waits_and_a_smaller_batch_ends_it(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    def cut(prompt: str) -> Any:
        return MODEL(prompt)

    choice = {"message": {"content": block()}, "finish_reason": "length"}
    short = httpx.Response(200, json={"choices": [choice], "usage": {}})
    sarvam.chat = [short, short]
    ids = read_session(reader, book, *IDEAS)
    rooms = [b["max_tokens"] for path, b in sarvam.requests if path.endswith("completions")]
    assert rooms[-2:] == [1200, 3600]
    assert texts(reader, None) == []  # A part of a reply is not used: the rest is not known.
    rows = sql(WAITING, reader.id)
    assert {(r["event"], r["attempts"], r["reason"]) for r in rows} == {
        (event, 1, "cut_reply") for event in ids
    }
    come_back(reader, sarvam, sql, cut, times=1)
    assert set(texts(reader)) == set(IDEAS.values())
    assert sql(WAITING, reader.id) == []


def test_a_failed_check_says_how_many_proposals_are_open(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat, sarvam.meaning = [MODEL], "no verdict here"
    read_session(reader, book, *list(IDEAS)[:3])
    assert {(r["reason"], r["unresolved"]) for r in sql(WAITING, reader.id)} == {("no_verdict", 3)}
    assert texts(reader, None) == []


def test_many_ideas_are_checked_in_parts(reader: Reader, sarvam: FakeSarvam, book: str) -> None:
    ideas = {f"Idea {n}: the {w} worries me.": f"Finds the {w} number {n} worrying."
             for n in range(2) for w in lab.MANY}  # fmt: skip
    model = scripted_model({w: Claim(w, m) for w, m in ideas.items()})
    sarvam.chat = [model] * 3
    read_session(reader, book, *ideas)
    assert set(texts(reader)) == set(ideas.values())
    shown = [
        b["messages"][1]["content"].count("<item ref=")
        for path, b in sarvam.requests
        if path.endswith("completions")
    ]
    assert sum(shown) >= 24 and max(shown) <= 16


# A memory that changes during a run ---------------------------------------------------------------


def test_what_waits_is_not_written_in_part(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    """One statement has a change of a memory and a new idea. The reader stops the memory first."""
    sarvam.chat = [block()]
    read_session(reader, book, PROMISE)
    old = memories(reader)[0]["id"]
    both = "The lamp feels like a warning now. The gate worries me a lot."
    alone = next(iter(IDEAS))
    new = block("Finds the gate worrying.", quote="The gate worries me a lot").removesuffix("END")
    free = block(IDEAS[alone], events="E2", quote=alone)

    def meanwhile(_: str) -> str:
        # The false model stops the server too, so this does what the button does.
        sql(
            "update memories set status = 'retracted', closed_by = 'reader',"
            " updated_at = clock_timestamp() where id = %s",
            old,
        )
        return WARNING.removesuffix("END") + new + free

    seen: list[list[str]] = []

    def after(prompt: str) -> str:
        rows = sql(
            "select text from memories where reader_id = %s and status = 'active'", reader.id
        )
        seen.append([row["text"] for row in rows])
        assert alone not in prompt  # Its words are done.
        add = block("Sees the lamp as a warning.", quote="The lamp feels like a warning")
        return add.removesuffix("END") + new + "END"

    sarvam.chat = [meanwhile, after]
    read_session(reader, book, both, alone)
    assert seen == [[IDEAS[alone]]]
    assert set(texts(reader)) == {
        "Sees the lamp as a warning.", "Finds the gate worrying.", IDEAS[alone]
    }  # fmt: skip
    outcomes = sql(
        "select outcome, count(*)::int as n from memory_proposals where reader_id = %s"
        " group by outcome", reader.id
    )  # fmt: skip
    assert {r["outcome"]: r["n"] for r in outcomes} == {"accepted": 4, "deferred": 2}
    assert sql(WAITING, reader.id) == []


# Deleted and private words ------------------------------------------------------------------------


@pytest.mark.parametrize("way", ["statement", "book history"])
def test_deleted_words_do_not_come_back_with_a_retry(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any, way: str
) -> None:
    words = next(iter(IDEAS))
    sarvam.chat = ["what?", "what?"]
    (event,) = read_session(reader, book, words)
    assert len(sql(WAITING, reader.id)) == 1
    path = f"/events/{event}" if way == "statement" else f"/history?book_id={book}"
    assert reader.request("DELETE", path).is_success
    assert sql(WAITING, reader.id) == []
    before = len(sarvam.requests)
    come_back(reader, sarvam, sql, MODEL, times=2)
    assert (texts(reader, None), len(sarvam.requests)) == ([], before)


def test_words_deleted_during_a_failing_run_leave_no_row(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    first, second = list(IDEAS)[:2]
    ids: list[str] = []

    def meanwhile(_: str) -> str:
        (row,) = sql(
            "select event_id::text as id from reader_events where reader_id = %s"
            " and payload ->> 'text' = %s", reader.id, first
        )  # fmt: skip
        ids.append(row["id"])
        sql("delete from reader_events where event_id = %s", row["id"])  # As the API does.
        return "what?"

    sarvam.chat = [meanwhile, "what?"]
    _, kept = read_session(reader, book, first, second)
    assert [r["event"] for r in sql(WAITING, reader.id)] == [kept]


def test_private_words_never_wait(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any, database_url: str
) -> None:
    quiet = str(uuid.uuid4())
    reader.ok("POST", f"/books/{book}/sessions", json={"session_id": quiet, "without_memory": True})
    private = say(reader, "The lamp is a secret.", quiet, book)
    reader.ok("POST", f"/sessions/{quiet}/end")
    for role in ("memory_writer", "postgres"):
        with (
            psycopg.connect(database_url) as conn,
            pytest.raises(psycopg.errors.CheckViolation),
            conn.transaction(force_rollback=True),
        ):
            as_role(conn, role, uuid.UUID(str(reader.id)))
            conn.execute(
                "insert into memory_waiting (event_id, reader_id, reason) values (%s, %s, 'cut')",
                (private, reader.id),
            )


def test_what_the_reader_ends_waits_no_more(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    """The reader keeps the waiting words by hand. The run must not read them again."""
    words = next(iter(IDEAS))
    sarvam.chat = ["what?", "what?"]
    (event,) = read_session(reader, book, words)
    reader.ok("POST", "/memories", json={"event_id": event})
    assert sql(WAITING, reader.id) == []
    come_back(reader, sarvam, sql, MODEL, times=2)
    assert texts(reader) == [words]


# At the same moment -------------------------------------------------------------------------------


def test_parallel_retries_write_each_idea_one_time(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = ["what?", "what?"]
    read_session(reader, book, *IDEAS)
    sarvam.chat = [MODEL] * 40
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: catch_up(reader), range(8)))
    catch_up(reader)
    assert sorted(texts(reader, None)) == sorted(IDEAS.values())
    assert sql(WAITING, reader.id) == []
    (row,) = sql("select count(*)::int as n from memory_proposals where reader_id = %s", reader.id)
    assert row["n"] == len(IDEAS)
    before = len(sarvam.requests)
    catch_up(reader)
    assert len(sarvam.requests) == before
