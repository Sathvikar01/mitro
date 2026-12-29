"""The rules that the database keeps for every role: private words, and one reader at a time."""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import psycopg
import pytest

from tests.conftest import ROOT, FakeSarvam, Reader
from tests.test_memory import (
    INSERT,
    PROMISE,
    SUPPORT,
    as_role,
    block,
    catch_up,
    correct,
    memories,
    prefer,
    read_session,
    say,
    texts,
)

INVALID = psycopg.errors.CheckViolation
DENIED = psycopg.errors.InsufficientPrivilege
NAMES = "insert into memory_checkpoints (event_id, reader_id, memory_ids) values (%s, %s, %s)"
CLOSE = (
    "update memories set status = 'retracted', closed_by = 'run', closed_said_at = now(),"
    " closed_event_ids = %s where id = %s"
)


@pytest.fixture
def book(reader: Reader) -> str:
    return reader.import_story()


@pytest.fixture
def memory(reader: Reader, sarvam: FakeSarvam, book: str) -> str:
    sarvam.chat = [block()]
    read_session(reader, book, PROMISE)
    return memories(reader)[0]["id"]


def quiet_session(reader: Reader, book: str) -> str:
    session = str(uuid.uuid4())
    reader.ok(
        "POST", f"/books/{book}/sessions", json={"session_id": session, "without_memory": True}
    )
    return session


@pytest.fixture
def private(reader: Reader, book: str) -> str:
    return say(reader, "I am afraid of the ferry.", quiet_session(reader, book), book)


# Private words ----------------------------------------------------------------------------------
@pytest.mark.parametrize("role", ["memory_writer", "postgres"])
def test_private_words_are_refused_as_a_source(
    reader: Reader, memory: str, private: str, database_url: str, role: str
) -> None:
    attempts: list[tuple[str, tuple[Any, ...]]] = [
        (SUPPORT, (memory, private, reader.id)),
        (NAMES, (private, reader.id, [uuid.UUID(memory)])),
        (CLOSE, ([uuid.UUID(private)], memory)),
        (
            "insert into memory_checkpoints (event_id, reader_id, source_embedding)"
            " values (%s, %s, (select array_agg(0.5) from generate_series(1, 768))"
            "::extensions.vector)",
            (private, reader.id),
        ),
        (INSERT, (reader.id, [uuid.UUID(private)], None, None, "active")),
    ]
    with psycopg.connect(database_url) as conn:
        for statement, values in attempts:
            with pytest.raises(INVALID), conn.transaction(force_rollback=True):
                as_role(conn, role, reader.id)
                conn.execute(statement, values)
        with conn.transaction(force_rollback=True):
            as_role(conn, role, reader.id)
            # That a run passed over the words may be said, but no name may be added later.
            conn.execute(NAMES, (private, reader.id, []))
            with pytest.raises((INVALID, DENIED)), conn.transaction():
                conn.execute("update memory_checkpoints set memory_ids = %s", ([uuid.uuid4()],))


def test_the_database_marks_the_words_of_a_private_session(
    reader: Reader, book: str, sql: Any
) -> None:
    session = quiet_session(reader, book)
    add = (
        "insert into reader_events (reader_id, session_id, event_type, author, payload,"
        " idempotency_key) values (%s, %s, %s, 'reader', '{\"text\": \"Words\"}', %s)"
        " returning event_id, without_memory"
    )
    (row,) = sql(add, reader.id, session, "REFLECTION_RECORDED", uuid.uuid4().hex)
    assert row["without_memory"] is True
    (other,) = sql(add, reader.id, session, "MEMORY_CORRECTED", uuid.uuid4().hex)
    assert other["without_memory"] is False
    with pytest.raises(DENIED):
        sql("update reader_events set without_memory = false where event_id = %s", row["event_id"])
    with pytest.raises(INVALID):
        sql("update reading_sessions set without_memory = false where id = %s", session)
    sql("delete from reading_sessions where id = %s", session)
    assert sql("select without_memory from reader_events where event_id = %s", row["event_id"]) == [
        {"without_memory": True}
    ]


def test_a_correction_in_a_private_session_still_counts(
    reader: Reader, memory: str, book: str
) -> None:
    quiet_session(reader, book)
    assert correct(reader, memory, "The lamp is only a lamp.").status_code == 200
    assert texts(reader) == ["The lamp is only a lamp."]


def test_only_statements_of_the_reader_close_a_memory(
    reader: Reader,
    new_reader: Callable[[], Reader],
    memory: str,
    database_url: str,
    sql: Any,
) -> None:
    good = uuid.UUID(say(reader, "I take it back."))
    foreign = uuid.UUID(say(new_reader(), "I take it back."))
    system = sql(
        "select event_id from reader_events where reader_id = %s and author = 'system' limit 1",
        reader.id,
    )[0]["event_id"]
    with psycopg.connect(database_url) as conn:
        for role in ("memory_writer", "postgres"):
            for closers in ([foreign], [good, foreign], [uuid.uuid4()], [system]):
                with pytest.raises(INVALID), conn.transaction(force_rollback=True):
                    as_role(conn, role, reader.id)
                    conn.execute(CLOSE, (closers, memory))
            with conn.transaction(force_rollback=True):
                as_role(conn, role, reader.id)
                assert conn.execute(CLOSE, ([good, good], memory)).rowcount == 1


def test_a_model_call_never_has_a_negative_price(sql: Any) -> None:
    add = (
        "insert into model_calls (request_id, service, model, status, latency_ms, cost_inr)"
        " values (gen_random_uuid(), 'chat', 'none', 'ok', 1, %s)"
    )
    sql(add, 0)
    for price in ("-0.01", "NaN"):
        with pytest.raises(INVALID):
            sql(add, price)


# One reader at a time ---------------------------------------------------------------------------
@pytest.fixture
def both(
    reader: Reader, new_reader: Callable[[], Reader], sarvam: FakeSarvam, book: str, memory: str
) -> dict[str, Any]:
    """Two readers with a memory each. The stranger also has a wish and a note."""
    stranger = new_reader()
    own = stranger.import_story()
    sarvam.chat = [block("Fears the red gate.", quote="The red gate frightens me")]
    read_session(stranger, own, "The red gate frightens me.")
    prefer(stranger, "Short answers, please.")
    catch_up(stranger)
    return {
        "stranger": stranger,
        "book": own,
        "memory": memories(stranger)[0]["id"],
        "theirs": memory,
        "event": memories(reader, None)[0]["evidence"][0]["event_id"],
    }


OWNED = (
    "memories",
    "memory_support",
    "memory_checkpoints",
    "memory_notes",
    "memory_links",
    "memory_link_hides",
    "memory_pins",
    "memory_runs",
    "memory_proposals",
    "memory_reviews",
    "memory_suggestions",
    "memory_suggestion_sources",
    "memory_moments",
    "reader_events",
)


def everything(sql: Any, reader: Reader) -> dict[str, Any]:
    return {
        table: sorted(map(str, sql(f"select * from {table} where reader_id = %s", reader.id)))
        for table in OWNED
    }


def test_no_memory_action_reaches_another_reader(
    reader: Reader, both: dict[str, Any], sql: Any
) -> None:
    stranger, mine, theirs = both["stranger"], both["memory"], both["theirs"]
    before = everything(sql, reader)
    path, key = f"/memories/{theirs}", uuid.uuid4().hex
    refused: list[tuple[str, str, Any]] = [
        ("GET", path, None),
        ("GET", f"{path}/near", None),
        ("GET", f"{path}/versions", None),
        ("POST", f"{path}/correction", {"text": "Mine now.", "idempotency_key": key}),
        ("POST", f"{path}/retraction", None),
        ("POST", f"{path}/restoration", None),
        ("POST", f"{path}/every-book", None),
        ("DELETE", path, None),
        ("DELETE", f"{path}?in_use=true", None),
        ("DELETE", f"/events/{both['event']}", None),
        ("POST", "/memories", {"event_id": both["event"], "text": "The lamp"}),
        ("POST", "/memory-links", {"one": mine, "two": theirs, "relation": "same"}),
        ("PUT", "/memory-links/hidden", {"one": mine, "two": theirs}),
        ("PUT", "/memories/pins", {"memory_ids": [theirs], "before": []}),
    ]
    for method, where, body in refused:
        answer = stranger.request(method, where, json=body)
        assert answer.status_code in (404, 409), (method, where, answer.status_code)
        assert "promise" not in answer.text and PROMISE not in answer.text
    for where in ("/memories", "/memories?q=lamp", "/memories/books", "/memory-links", "/history"):
        assert "promise" not in str(stranger.ok("GET", where))
    catch_up(stranger)
    assert everything(sql, reader) == before


@pytest.mark.parametrize("role", ["authenticated", "memory_writer"])
def test_the_roles_of_the_api_see_and_change_one_reader_only(
    reader: Reader, both: dict[str, Any], database_url: str, sql: Any, role: str
) -> None:
    before = everything(sql, reader)
    who, mine = both["stranger"].id, uuid.UUID(both["memory"])
    theirs, event = uuid.UUID(both["theirs"]), uuid.UUID(both["event"])
    own = uuid.UUID(say(both["stranger"], "Words of my own."))
    attempts: list[tuple[str, tuple[Any, ...]]] = [
        ("delete from memories where id = %s", (theirs,)),
        ("update memories set status = 'retracted' where id = %s", (theirs,)),
        ("delete from reader_events where event_id = %s", (event,)),
        ("delete from memory_checkpoints where event_id = %s", (event,)),
        ("update memory_checkpoints set memory_ids = '{}' where event_id = %s", (event,)),
        ("update memory_checkpoints set final = true where event_id = %s", (event,)),
        (SUPPORT, (mine, event, who)),
        (SUPPORT, (theirs, own, who)),
        (SUPPORT, (theirs, event, reader.id)),
        (NAMES, (own, who, [theirs])),
        (NAMES, (event, who, [mine])),
        (INSERT, (who, [event], None, None, "active")),
        (INSERT, (reader.id, [event], None, None, "active")),
        (INSERT, (who, [own], None, theirs, "active")),
        (CLOSE, ([event], mine)),
        (
            "insert into memory_notes (explanation_event_id, memory_id, reader_id)"
            " values (%s, %s, %s)",
            (own, theirs, who),
        ),
        (
            "insert into memory_suggestion_sources (suggestion_id, memory_id, event_id, reader_id)"
            " values (gen_random_uuid(), %s, %s, %s)",
            (theirs, event, who),
        ),
        ("insert into memory_pins (memory_id, reader_id, place) values (%s, %s, 1)", (theirs, who)),
        ("select app.release_corrections(%s)", ([event],)),
    ]
    with psycopg.connect(database_url, autocommit=True) as conn:
        for table in OWNED:
            with conn.transaction():
                as_role(conn, role, who)
                query = f"select count(*) from {table} where reader_id <> %s"
                assert conn.execute(query, (who,)).fetchone() == (0,), table
        for statement, values in attempts:
            try:
                with conn.transaction():
                    as_role(conn, role, who)
                    found = conn.execute(statement, values)
                    assert found.rowcount == 0 or statement.startswith("select"), statement
            except psycopg.Error as error:
                assert isinstance(error, (INVALID, DENIED)), (statement, error)
    assert everything(sql, reader) == before


def test_each_function_with_the_rights_of_the_owner_is_known(sql: Any) -> None:
    """A new one that a signed-in reader or the bot can call needs a look at whose rows it reads."""
    rows = sql(
        "select p.oid::regprocedure::text as name, p.proconfig as config, array(select role from"
        "  unnest(array['anon', 'authenticated', 'memory_writer', 'companion_service']) as role"
        "  where has_function_privilege(role, p.oid, 'execute')) as roles"
        " from pg_proc p where p.pronamespace = 'app'::regnamespace and p.prosecdef"
    )
    assert all(row["config"] == ['search_path=""'] for row in rows)
    both, writer, bot = ["authenticated", "memory_writer"], ["memory_writer"], ["companion_service"]
    assert {row["name"]: row["roles"] for row in rows if row["roles"]} == {
        "app.can_read_book(uuid)": both,
        "app.count_paid_start()": both,
        "app.delete_reader()": both,
        "app.guest_spending()": both,
        "app.is_guest()": both,
        "app.mark_sample()": both,
        "app.hold_payment(uuid,numeric,numeric,uuid,numeric)": both,
        "app.settle_payment(uuid)": both,
        "app.spend_today_inr()": both,
        "app.release_corrections(uuid[])": writer,
        "app.claim_deliveries(integer)": bot,
        "app.claim_messages(integer)": bot,
        "app.delete_old_guests(integer)": bot,
        "app.finish_delivery(uuid,text,text)": bot,
        "app.finish_message(uuid,text,text,text,text)": bot,
        "app.may_send(uuid,bigint)": bot,
        "app.telegram_confirm(bigint)": bot,
        "app.telegram_open(text,bigint)": bot,
        "app.telegram_reader(bigint)": bot,
        "app.telegram_seen(bigint)": bot,
        "app.claim_dreams(integer)": bot,
        "app.live_problems()": bot,
        "app.record_server_error(text,text)": bot,
        "app.telegram_stop(bigint)": bot,
    }


def test_only_the_schedule_dreams_without_a_request_of_the_reader() -> None:
    """The database chooses the readers for it, and leaves out who turned it off. A new caller needs
    the same rule first."""
    package = Path(ROOT / "backend/mitro")
    code = {
        str(path.relative_to(package)).replace("\\", "/"): path.read_text(encoding="utf-8")
        for path in package.rglob("*.py")
    }

    def callers(call: str) -> set[str]:
        return {name for name, text in code.items() if re.search(call, text)}

    assert callers(r"(?<!def )\bconsolidate\(") == {"memory/center.py"}
    assert callers(r"\bcenter\.(catch_up|look_back)\b") == {"api.py"}
    assert callers(r"\bcenter\.dream\b") == callers(r"claim_dreams\(") == {"memory/schedule.py"}
    assert callers(r"(?<!def )\bdream_for_absent\(") == {"companion/routes.py"}
    # The writer role is what a run needs, and the work of the bot never takes it.
    assert not {name for name in callers(r"\bwriter_tx\(") if name.startswith("companion/")}
