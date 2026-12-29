from __future__ import annotations

import json
import re
import time
import uuid
from collections.abc import Callable
from typing import Any

import psycopg
import pytest
from conftest import Reader, make_token, reply
from fastapi.testclient import TestClient


@pytest.fixture
def pair(new_reader: Callable[[], Reader], sarvam: Any) -> dict[str, Any]:
    """Reader A with one row in every reader-owned table, and reader B with nothing."""
    owner, stranger = new_reader(), new_reader()
    book = owner.import_story()
    session = owner.open(book)
    passage = owner.passages(book)[1]
    owner.move(book, passage["id"], session_id=session)
    highlight = str(uuid.uuid4())
    owner.ok(
        "POST",
        f"/books/{book}/highlights",
        json={
            "id": highlight,
            "passage_id": passage["id"],
            "start_offset": 0,
            "end_offset": 5,
            "note": "Private note",
        },
    )
    sarvam.chat = [reply("Meera carried a lamp.", "P1 | Meera carried a brass lamp")]
    answer = owner.ask(book, "Who carried the lamp?", answer_language="en").json()
    asked = "ACTION: ADD\nKIND: episodic\nQUOTE {}: Who carried the lamp\n" + (
        "MEMORY: Asked who carried the lamp.\nEND"
    )
    sarvam.chat = [asked.format("E3")]
    owner.ok("POST", f"/sessions/{session}/end")
    owner.ok("POST", "/memories/consolidation")
    memory = owner.ok("GET", "/memories")[0]["id"]
    sarvam.chat, sarvam.pick = [reply("It was Meera.", "P1 | Meera carried a brass lamp")], "M1"
    again = owner.ask(book, "Who carried the lamp?", answer_language="en").json()
    assert again["memories"][0]["memory_id"] == memory
    sarvam.chat = [asked.format("E1")]
    owner.ok("POST", "/memories/consolidation")  # The second question supports the memory.
    wish = {
        **{"event_type": "PREFERENCE_STATED", "preference": "in_own_words"},
        "value": "Answer in short sentences.",
    }
    body = {"statement": wish, "idempotency_key": uuid.uuid4().hex}
    owner.ok("POST", "/statements", json=body)
    sarvam.chat = ["NONE"]
    owner.ok("POST", "/memories/consolidation")
    [wish_id] = [m["id"] for m in owner.ok("GET", "/memories?part=wishes")]
    owner.ok("PUT", "/memories/pins", json={"memory_ids": [wish_id], "before": []})
    pages = []
    for words in ("The lamp waits.", "The letter waits.", "The parrot waits."):
        said = {"event_type": "REFLECTION_RECORDED", "text": words}
        body = {"statement": said, "book_id": book, "idempotency_key": uuid.uuid4().hex}
        event = owner.ok("POST", "/statements", json=body)["event_id"]
        pages.append(owner.ok("POST", "/memories", json={"event_id": event})["id"])
    two = {"one": pages[0], "two": pages[1]}
    link = owner.ok("POST", "/memory-links", json={**two, "relation": "same"})["id"]
    owner.ok("PUT", "/memory-links/hidden", json={"one": pages[0], "two": pages[2]})
    said = {"event_type": "REFLECTION_RECORDED", "text": "The gate is open."}
    owner.ok("POST", "/statements", json={"statement": said, "idempotency_key": uuid.uuid4().hex})
    sarvam.chat = ["what?", "what?"]  # The statement waits after a reply that cannot be read.
    owner.ok("POST", "/memories/consolidation")
    return {
        "owner": owner,
        "stranger": stranger,
        "book": book,
        "session": session,
        "passage": passage["id"],
        "highlight": highlight,
        "question": answer["question_event_id"],
        "explanation": answer["explanation_event_id"],
        "memory": memory,
        "link": link,
    }


def test_stranger_gets_404_for_everything(pair: dict[str, Any], sql: Any) -> None:
    b, key = pair["book"], uuid.uuid4().hex
    question = {"question": "What is this?", "answer_language": "en", "idempotency_key": key}
    selection = {"passage_id": pair["passage"], "start_offset": 0, "end_offset": 5}
    move = {"passage_id": pair["passage"], "movement": "read", "idempotency_key": key}
    attempts = [
        ("GET", f"/books/{b}", {}),
        ("GET", f"/books/{b}/chapters/1", {}),
        ("GET", f"/books/{b}/search?q=lamp", {}),
        ("DELETE", f"/books/{b}", {}),
        ("POST", f"/books/{b}/sessions", {"json": {"session_id": str(uuid.uuid4())}}),
        ("POST", f"/books/{b}/questions", {"json": question}),
        (
            "POST",
            f"/books/{b}/highlights",
            {"json": {"id": str(uuid.uuid4()), **selection}},
        ),
        (
            "POST",
            f"/books/{b}/transcriptions",
            {
                "files": {"audio": ("a.webm", b"x", "audio/webm")},
                "data": {"seconds": "2", "idempotency_key": key},
            },
        ),
        ("POST", f"/sessions/{pair['session']}/end", {}),
        ("GET", f"/memories/{pair['memory']}/versions", {}),
        ("GET", f"/memories/{pair['memory']}/near", {}),
        ("DELETE", f"/memory-links/{pair['link']}", {}),
        ("POST", f"/memories/{pair['memory']}/every-book", {}),
        ("PATCH", f"/highlights/{pair['highlight']}", {"json": {"note": "mine now"}}),
        ("DELETE", f"/highlights/{pair['highlight']}", {}),
        ("POST", f"/explanations/{pair['explanation']}/audio", {}),
        ("DELETE", f"/events/{pair['question']}", {}),
        (
            "POST",
            f"/memories/{pair['memory']}/correction",
            {"json": {"text": "Mine now", "idempotency_key": key}},
        ),
        ("POST", f"/memories/{pair['memory']}/retraction", {}),
        ("DELETE", f"/memories/{pair['memory']}", {}),
        ("GET", f"/memories/{pair['memory']}", {}),
    ]
    stranger: Reader = pair["stranger"]
    for method, path, extra in attempts:
        response = stranger.request(method, path, **extra)
        assert response.status_code == 404, f"{method} {path}: {response.status_code}"
    moved = stranger.request("PUT", f"/books/{b}/progress", json=move)
    assert moved.status_code == 409
    for path in ("highlights", "highlights?chapter=1", "questions?chapter=1"):
        assert stranger.ok("GET", f"/books/{b}/{path}") == []
    for path in ("/memories", f"/memories?book_id={b}", "/memories/books", "/memory-links"):
        assert stranger.ok("GET", path) == []
    assert all(not rows for rows in stranger.ok("GET", "/history").values())
    assert b not in [book["id"] for book in stranger.ok("GET", "/books")]
    # The owner still has everything.
    assert sql("select note from highlights where id = %s", pair["highlight"])[0]["note"] == (
        "Private note"
    )


# test_companion.py fills these and looks at them as a stranger.
COMPANION = (
    "companion_settings",
    "briefings",
    "briefing_scenes",
    "briefing_hides",
    "chapter_recaps",
    "reading_plans",
    "connections",
    "connection_checks",
    "telegram_links",
    "telegram_codes",
    "deliveries",
)
TABLES = {
    "profiles": "id",
    "books": "owner_id",
    "reading_sessions": "reader_id",
    "reading_progress": "reader_id",
    "highlights": "reader_id",
    "reader_events": "reader_id",
    "model_calls": "reader_id",
    "memories": "reader_id",
    "memory_notes": "reader_id",
    "memory_support": "reader_id",
    "memory_spans": "reader_id",
    "memory_waiting": "reader_id",
    "memory_pins": "reader_id",
    "memory_links": "reader_id",
    "memory_link_hides": "reader_id",
    "memory_runs": "reader_id",
    "memory_checkpoints": "reader_id",
    "memory_proposals": "reader_id",
}


def as_role(conn: psycopg.Connection, role: str, reader_id: uuid.UUID | None) -> None:
    conn.execute(
        "select set_config('request.jwt.claim.sub', %s, true),"
        " set_config('request.jwt.claims', %s, true)",
        (str(reader_id or ""), json.dumps({"sub": str(reader_id)})),
    )
    conn.execute(f"set local role {role}")


def test_row_level_security_hides_rows_without_the_api(
    pair: dict[str, Any], database_url: str
) -> None:
    owner, stranger = pair["owner"].id, pair["stranger"].id
    with psycopg.connect(database_url) as conn:
        for table, column in TABLES.items():
            for who, visible in ((owner, True), (stranger, False)):
                with conn.transaction(force_rollback=True):
                    as_role(conn, "authenticated", who)
                    row = conn.execute(
                        f"select count(*) from {table} where {column} = %s", (owner,)
                    ).fetchone()
                    assert row is not None
                    assert (row[0] > 0) is visible, (table, visible)
        for table in ("chapters", "passages"):
            with conn.transaction(force_rollback=True):
                as_role(conn, "authenticated", stranger)
                row = conn.execute(
                    f"select count(*) from {table} where book_id = %s", (pair["book"],)
                ).fetchone()
                assert row == (0,)


def test_forged_rows_and_anonymous_access_are_refused(
    pair: dict[str, Any], database_url: str, shared_book: str
) -> None:
    owner, stranger = pair["owner"].id, pair["stranger"].id
    forged = [
        (
            "insert into reader_events (reader_id, event_type, author, payload, idempotency_key)"
            " values (%s, 'REFLECTION_RECORDED', 'reader', '{\"text\": \"x\"}', 'forged-key')",
            (owner,),
        ),
        (
            "insert into reader_events (reader_id, book_id, event_type, author, payload,"
            " idempotency_key) values (%s, %s, 'REFLECTION_RECORDED', 'reader', '{}', 'forged-2')",
            (stranger, pair["book"]),
        ),
        ("update profiles set is_synthetic = false where id = %s", (stranger,)),
        ("update passages set content = 'changed' where book_id = %s", (shared_book,)),
    ]
    with psycopg.connect(database_url) as conn:
        for statement, params in forged:
            with (
                pytest.raises(psycopg.errors.InsufficientPrivilege),
                conn.transaction(force_rollback=True),
            ):
                as_role(conn, "authenticated", stranger)
                conn.execute(statement, params)
        for table in (*TABLES, "chapters", "passages"):
            with (
                pytest.raises(psycopg.errors.InsufficientPrivilege),
                conn.transaction(force_rollback=True),
            ):
                as_role(conn, "anon", None)
                conn.execute(f"select * from {table}")


def test_shared_books_are_readable_but_cannot_be_deleted(reader: Reader, shared_book: str) -> None:
    assert reader.ok("GET", f"/books/{shared_book}")["imported"] is False
    assert reader.request("DELETE", f"/books/{shared_book}").status_code == 404


@pytest.mark.parametrize(
    "changes",
    [
        {"exp": int(time.time()) - 5},
        {"aud": "other"},
        {"iss": "https://evil.example/auth/v1"},
        {"role": "anon"},
        {"role": "anon", "is_anonymous": True},
        {"sub": "not-a-uuid"},
    ],
)
def test_wrong_tokens_are_refused(app_client: TestClient, changes: dict[str, Any]) -> None:
    token = make_token(uuid.uuid4(), **changes)
    response = app_client.get("/api/v1/books", headers={"authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_a_new_token_works_when_the_server_clock_is_slow(reader: Reader) -> None:
    token = make_token(reader.id, iat=int(time.time()) + 3)
    response = reader.client.get("/api/v1/books", headers={"authorization": f"Bearer {token}"})
    assert response.status_code == 200


def test_missing_token_is_refused_on_every_route(app_client: TestClient) -> None:
    paths = app_client.get("/api/v1/openapi.json").json()["paths"]
    assert len(paths) > 15
    for path, methods in paths.items():
        # Public on purpose. The status has only codes: test_alerts.py.
        if path in ("/api/v1/health", "/api/v1/status"):
            continue
        for method in methods:
            url = path.replace("{ordinal}", "1")
            for name in re.findall(r"{(\w+)}", url):
                url = url.replace(f"{{{name}}}", str(uuid.uuid4()))
            assert app_client.request(method, url).status_code == 401, (method, path)


def test_a_deleted_account_leaves_nothing_and_takes_nothing_of_others(
    pair: dict[str, Any], shared_book: str, sql: Any
) -> None:
    owner, stranger = pair["owner"], pair["stranger"]
    stranger.read_to(shared_book, "torn letter")
    tables = [
        row["name"]
        for row in sql(
            "select c.oid::regclass::text as name from pg_class c where c.relkind = 'r'"
            " and c.relnamespace in ('public'::regnamespace, 'auth'::regnamespace)"
        )
    ]

    def rows_of(reader: Reader) -> dict[str, list[str]]:
        found = {
            table: [
                row["words"]
                for row in sql(
                    f"select t::text as words from {table} t where t::text like %s order by 1",
                    f"%{reader.id}%",
                )
            ]
            for table in tables
        }
        return {table: rows for table, rows in found.items() if rows}

    mine, others = rows_of(owner), rows_of(stranger)
    assert {"auth.users", "profiles", "books", "reader_events", "memories"} <= set(mine)
    assert "reader_events" in others
    passages = sql("select count(*) as n from passages where book_id = %s", pair["book"])
    assert passages[0]["n"] > 0

    assert owner.request("DELETE", "/me").status_code == 204

    assert rows_of(owner) == {}
    assert rows_of(stranger) == others
    for table in ("passages", "chapters"):
        assert not sql(f"select 1 from {table} where book_id = %s", pair["book"])
    # The token still works for some minutes, but there is nobody behind it.
    assert owner.request("GET", "/me").json()["error"]["code"] == "no_profile"


def test_api_role_reads_nothing_without_a_reader(database_url: str, shared_book: str) -> None:
    with psycopg.connect(database_url) as conn:
        for table in (*TABLES, *COMPANION, "passages"):
            with (
                pytest.raises(psycopg.errors.InsufficientPrivilege),
                conn.transaction(force_rollback=True),
            ):
                conn.execute("set local role serene_api")
                conn.execute(f"select * from public.{table}")
        with conn.transaction(force_rollback=True):
            conn.execute("set local role serene_api")
            conn.execute("select set_config('role', 'authenticated', true)")
            assert conn.execute("select count(*) from books").fetchone() != (0,)


def test_the_cost_of_a_deleted_account_still_counts_for_the_day(
    new_reader: Callable[[], Reader], sql: Any, database_url: str
) -> None:
    """With a demo account and without one."""
    gone, reader = new_reader(), new_reader()
    sql("delete from model_calls")
    sql("delete from paid_starts")
    sql(
        "insert into model_calls (reader_id, request_id, service, model, status, latency_ms,"
        " cost_inr) values (%s, gen_random_uuid(), 'tts', 'x', 'ok', 1, 50)",
        gone.id,
    )
    sql("delete from auth.users where id = %s", gone.id)
    try:
        with psycopg.connect(database_url) as conn:
            conn.execute(
                "select set_config('request.jwt.claim.sub', %s, true),"
                " set_config('request.jwt.claims', %s, true)",
                (str(reader.id), json.dumps({"sub": str(reader.id)})),
            )
            allowed = [
                conn.execute(
                    "select allowed from app.hold_payment("
                    "gen_random_uuid(), 0, %s::numeric, %s::uuid, 0)",
                    (pool, demo),
                ).fetchone()
                for demo in (None, uuid.uuid4())
                for pool in (49, 50)
            ]
            conn.rollback()
        assert allowed == [(False,), (True,)] * 2
    finally:
        sql("delete from model_calls")
