"""A visitor without an account: what they can do, what they cost, and the sample history."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import psycopg
import pytest
from conftest import (
    ROOT,
    STORY,
    FakeSarvam,
    FakeTelegram,
    Reader,
    make_token,
    reply,
    run_tick,
)
from fastapi.testclient import TestClient
from test_memory import say

from mitro.ingestion import build_book, parse_file
from mitro.memory import gate, sample

QUESTION = "Why did Meera bring the lamp?"


@pytest.fixture
def new_guest(app_client: TestClient, sql: Any) -> Callable[[], Reader]:
    """As `signInAnonymously` does: a user without an email, and a token that says so."""

    def create() -> Reader:
        user_id = uuid.uuid4()
        sql("insert into auth.users (id, is_anonymous) values (%s, true)", user_id)
        made = Reader(app_client, user_id)
        made.headers = {"authorization": f"Bearer {make_token(user_id, is_anonymous=True)}"}
        return made

    return create


@pytest.fixture
def guest(new_guest: Callable[[], Reader]) -> Reader:
    return new_guest()


@pytest.fixture
def clean_money(sql: Any) -> Iterator[None]:
    sql("delete from model_calls")
    sql("delete from paid_starts")
    yield
    sql("delete from model_calls")
    sql("delete from paid_starts")


@pytest.fixture(scope="module")
def demo_books(database_url: str) -> Iterator[None]:
    """The two public books, as scripts/seed_shared_books.py stores them, without vectors."""
    ids = []
    with psycopg.connect(database_url, autocommit=True) as conn:
        for name in ("alices-adventures-in-wonderland.epub", "the-home-and-the-world.txt"):
            data = (ROOT / "demo-books" / name).read_bytes()
            parsed, file_format = parse_file(data, name)
            built = build_book(parsed, file_format, data, owner_id=None)
            ids.append(built.book["id"])
            with conn.transaction(), conn.cursor() as cursor:
                for table, rows in (
                    ("books", [built.book]),
                    ("chapters", built.chapters),
                    ("passages", built.passages),
                ):
                    marks = ", ".join(["%s"] * len(rows[0]))
                    cursor.executemany(
                        f"insert into {table} ({', '.join(rows[0])}) values ({marks})",
                        [list(row.values()) for row in rows],
                    )
        yield
        conn.execute("delete from books where id = any(%s)", (ids,))


def spend(sql: Any, reader: Reader, calls: int, inr: float = 0) -> None:
    sql(
        "insert into model_calls (reader_id, request_id, service, model, status, latency_ms,"
        " cost_inr, created_at) select %s, gen_random_uuid(), 'chat', 'x', 'ok', 1, %s,"
        " now() - interval '2 minutes' from generate_series(1, %s)",  # Not too fast.
        reader.id,
        inr,
        calls,
    )


def upgrade(sql: Any, reader: Reader) -> None:
    """What the sign-in service does. The old token stays valid, and still says "anonymous"."""
    sql("update auth.users set email = 'now@test', is_anonymous = false where id = %s", reader.id)


def code(response: Any) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


# What a guest can do ------------------------------------------------------------------------


def test_a_guest_reads_and_asks(guest: Reader, shared_book: str, sarvam: FakeSarvam) -> None:
    assert guest.ok("GET", "/me")["is_guest"] is True
    guest.read_to(shared_book, "torn letter")
    sarvam.chat = [reply("Because of the dark steps.", "P1 | carried a brass lamp")]
    assert guest.ask(shared_book, QUESTION, answer_language="en").status_code == 200
    assert len(guest.ok("GET", "/history")["questions"]) == 1


def test_a_guest_adds_no_book_and_links_no_chat(guest: Reader, sarvam: FakeSarvam) -> None:
    refused = guest.upload(STORY.encode())
    assert code(refused) == (403, "account_needed")
    assert refused.json()["error"]["message"] == "Create a free account to add your own books."
    assert code(guest.request("POST", "/companion/telegram/link")) == (403, "account_needed")
    assert sarvam.requests == []


def test_the_old_token_of_a_guest_works_as_a_full_reader_after_the_change(
    guest: Reader, sql: Any
) -> None:
    upgrade(sql, guest)
    assert guest.ok("GET", "/me")["is_guest"] is False
    assert guest.upload(STORY.encode()).status_code == 201


def test_a_token_without_the_claim_does_not_hide_a_guest(guest: Reader) -> None:
    guest.headers = {"authorization": f"Bearer {make_token(guest.id)}"}
    assert guest.ok("GET", "/me")["is_guest"] is True
    assert code(guest.upload(STORY.encode())) == (403, "account_needed")


# What guests cost ---------------------------------------------------------------------------


def test_a_guest_has_a_small_number_of_calls(
    guest: Reader, reader: Reader, shared_book: str, sql: Any, sarvam: FakeSarvam, clean_money: None
) -> None:
    for person in (guest, reader):
        person.read_to(shared_book, "torn letter")
        spend(sql, person, 30)
    refused = guest.ask(shared_book, QUESTION)
    assert code(refused) == (429, "guest_limit")
    assert refused.json()["error"]["message"] == (
        "Create a free account to ask more questions. Your place and notes stay."
    )
    assert sarvam.requests == []
    assert not sql("select 1 from paid_starts where reader_id = %s", guest.id)

    sarvam.chat = [reply("Because of the dark steps.", "P1 | carried a brass lamp")] * 2
    assert reader.ask(shared_book, QUESTION, answer_language="en").status_code == 200
    upgrade(sql, guest)
    assert guest.ask(shared_book, QUESTION, answer_language="en").status_code == 200


def test_all_guests_share_one_sum(
    new_guest: Any, reader: Reader, shared_book: str, sql: Any, sarvam: FakeSarvam, clean_money: Any
) -> None:
    """Neither a new guest, nor the end of the old one, nor its account gives new money."""
    first, second, third = new_guest(), new_guest(), new_guest()
    spend(sql, first, 1, 20)
    spend(sql, second, 1, 20)
    assert first.request("DELETE", "/me").status_code == 204
    upgrade(sql, second)
    third.read_to(shared_book, "torn letter")
    assert code(third.ask(shared_book, QUESTION)) == (429, "guest_limit")
    assert sarvam.requests == []
    reader.read_to(shared_book, "torn letter")
    sarvam.chat = [reply("Because of the dark steps.", "P1 | carried a brass lamp")]
    assert reader.ask(shared_book, QUESTION, answer_language="en").status_code == 200


def as_reader(conn: psycopg.Connection, reader: Reader) -> None:
    conn.execute(
        "select set_config('role', 'authenticated', true),"
        " set_config('request.jwt.claim.sub', %s, true),"
        " set_config('request.jwt.claims', %s, true)",
        (str(reader.id), json.dumps({"sub": str(reader.id)})),
    )


def hold(url: str, reader: Reader, inr: float, most: float) -> bool:
    """The two questions of `enforce_limits`, in a transaction of its own."""
    with psycopg.connect(url) as conn:
        as_reader(conn, reader)
        conn.execute(
            "select app.hold_payment(gen_random_uuid(), %s::numeric, 1000, null, 0)", (inr,)
        )
        row = conn.execute("select app.guest_spending()").fetchone()
        assert row is not None
        if row[0] is not None and row[0] > most:
            conn.rollback()
            return False
        return True


def test_guests_at_the_same_moment_cannot_pass_their_limit(
    new_guest: Any, database_url: str, clean_money: None
) -> None:
    guests = [new_guest() for _ in range(4)]
    with ThreadPoolExecutor(12) as pool:
        tries = pool.map(lambda n: hold(database_url, guests[n % 4], 1, 3), range(12))
        assert list(tries).count(True) == 3


def test_a_call_that_still_runs_counts_after_the_account_is_gone(
    new_guest: Any, database_url: str, sql: Any, clean_money: None
) -> None:
    first, second = new_guest(), new_guest()
    assert hold(database_url, first, 3, 3)
    assert first.request("DELETE", "/me").status_code == 204
    assert sql("select cost_inr::int as inr, by_guest, reader_id from model_calls") == [
        {"inr": 3, "by_guest": True, "reader_id": None}
    ]
    assert not hold(database_url, second, 1, 3)


# The sample ---------------------------------------------------------------------------------


def test_the_sample_fills_each_page_and_costs_nothing(
    guest: Reader, demo_books: None, sarvam: FakeSarvam, sql: Any
) -> None:
    assert guest.request("POST", "/sample").status_code == 204
    history = guest.ok("GET", "/history")
    counts = {name: len(rows) for name, rows in history.items() if name != "next"}
    assert counts == {
        "sessions": 6,
        "questions": 2,
        "reflections": 5,
        "preferences": 1,
        "highlights": 4,
    }
    for question in history["questions"]:
        assert question["explanation"]["citations"]
    today = guest.ok("GET", "/companion/today")
    assert today["book"]["title"].startswith("The Home")
    assert sum(today["week"]["days"]) >= 4 and today["week"]["minutes"] > 0
    pages = guest.ok("GET", "/memories?part=pages")
    assert len(pages) == 7 and len(guest.ok("GET", "/memories?part=wishes")) == 1
    assert guest.ok("GET", "/me")["is_synthetic"] is True
    # Later reading does not pay for a second look at the script.
    assert guest.ok("POST", "/memories/consolidation")["outcome"] == "idle"
    assert sarvam.requests == []
    assert not sql("select 1 from model_calls where reader_id = %s", guest.id)


def test_each_memory_of_the_sample_is_the_words_of_its_event(
    guest: Reader, demo_books: None, sql: Any
) -> None:
    guest.ok("POST", "/sample")
    rows = sql(
        "select m.text, m.event_ids, e.reader_id, e.author,"
        " app.own_words(e.event_type, e.payload) as said from memories m"
        " join reader_events e on e.event_id = any(m.event_ids) where m.reader_id = %s",
        guest.id,
    )
    assert len(rows) == 8
    for row in rows:
        gate.check_safe(row["text"])
        assert row["text"] == row["said"] and len(row["event_ids"]) == 1
        assert (row["reader_id"], row["author"]) == (guest.id, "reader")


def test_the_quotes_of_the_sample_stand_in_what_was_read(
    guest: Reader, demo_books: None, sql: Any
) -> None:
    guest.ok("POST", "/sample")
    cited = sql(
        "select p.content, c ->> 'quote' as quote, p.seq, (q.payload ->> 'furthest_seq')::int as"
        " furthest from reader_events e cross join jsonb_array_elements(e.payload -> 'citations') c"
        " join passages p on p.id::text = c ->> 'passage_id' join reader_events q"
        " on q.event_id::text = e.payload ->> 'question_event_id' where e.reader_id = %s",
        guest.id,
    )
    assert len(cited) == 3
    assert all(row["quote"] in row["content"] and row["seq"] <= row["furthest"] for row in cited)
    marks = sql(
        "select h.quote, substr(p.content, h.start_offset + 1, h.end_offset - h.start_offset) as"
        " there from highlights h join passages p on p.id = h.passage_id where h.reader_id = %s",
        guest.id,
    )
    assert marks and all(row["quote"] == row["there"] for row in marks)


def test_the_sample_is_only_for_an_empty_guest(
    guest: Reader, reader: Reader, demo_books: None, shared_book: str, sql: Any
) -> None:
    assert code(reader.request("POST", "/sample")) == (403, "guests_only")
    guest.open(shared_book)
    assert code(guest.request("POST", "/sample")) == (409, "not_empty")
    assert guest.ok("GET", "/me")["is_synthetic"] is False  # The refusal changed nothing.
    guest.ok("DELETE", "/history")
    assert guest.request("POST", "/sample").status_code == 204
    assert code(guest.request("POST", "/sample")) == (409, "not_empty")
    # A full account keeps the sample until the reader deletes the history. The mark stays.
    upgrade(sql, guest)
    assert guest.ok("GET", "/history")["sessions"]
    guest.ok("DELETE", "/history")
    assert guest.ok("GET", "/memories") == []
    assert guest.ok("GET", "/me")["is_synthetic"] is True


def test_two_presses_make_one_sample(guest: Reader, demo_books: None) -> None:
    with ThreadPoolExecutor(2) as pool:
        states = pool.map(lambda _: guest.request("POST", "/sample").status_code, range(2))
        assert sorted(states) == [204, 409]


def test_a_chosen_language_and_reading_without_memory_do_not_stop_the_sample(
    guest: Reader, demo_books: None
) -> None:
    chosen = {"event_type": "PREFERENCE_STATED", "preference": "answer_language", "value": "hi"}
    body = {"statement": chosen, "idempotency_key": uuid.uuid4().hex}
    guest.ok("POST", "/statements", json=body)
    guest.headers["x-mitro-memory"] = "off"
    assert guest.request("POST", "/sample").status_code == 204
    assert len(guest.ok("GET", "/memories")) == 8


def test_without_the_two_books_there_is_no_sample(guest: Reader, monkeypatch: Any) -> None:
    monkeypatch.setattr(sample, "VISITS", (sample.Visit(1, "No such book", "words"),))
    assert code(guest.request("POST", "/sample")) == (503, "no_sample")
    assert guest.ok("GET", "/me")["is_synthetic"] is False


# Guests who do not come back ----------------------------------------------------------------


def test_the_schedule_deletes_guests_who_did_nothing_for_30_days(
    telegram: FakeTelegram, reader: Reader, new_guest: Any, shared_book: str, sql: Any
) -> None:
    gone, fresh, active = new_guest(), new_guest(), new_guest()
    for person in (gone, active, reader):
        person.read_to(shared_book, "torn letter")
        sql(
            "update profiles set created_at = now() - interval '40 days',"
            " updated_at = now() - interval '40 days' where id = %s",
            person.id,
        )
    sql("delete from reader_events where reader_id = any(%s)", [gone.id, reader.id])
    sql(
        "update reading_progress set updated_at = now() - interval '31 days'"
        " where reader_id = any(%s)",
        [gone.id, reader.id],
    )
    run_tick(reader)
    left = {row["id"] for row in sql("select id from auth.users")}
    assert gone.id not in left
    assert {fresh.id, active.id, reader.id} <= left


def test_the_schedule_does_not_dream_for_a_guest(
    guest: Reader, reader: Reader, shared_book: str, sql: Any
) -> None:
    def waiting() -> set[str]:
        sql("delete from dream_turns")
        found = {str(row["reader"]) for row in sql("select reader from app.claim_dreams(1000)")}
        return found & {str(guest.id), str(reader.id)}  # Other tests leave readers here too.

    for person in (guest, reader):
        say(person, "The lamp is like my grandmother.", person.open(shared_book), shared_book)
        sql(
            "update reading_sessions set started_at = now() - interval '2 hours',"
            " last_activity_at = now() - interval '1 hour' where reader_id = %s",
            person.id,
        )
    assert waiting() == {str(reader.id)}
    sql("update auth.users set is_anonymous = false where id = %s", guest.id)
    assert waiting() == {str(reader.id), str(guest.id)}


def test_the_rollback_removes_all_of_it_and_the_migration_comes_back(database_url: str) -> None:
    name = "20261229150000_guests.sql"
    parts = "select count(*) from pg_proc where pronamespace = 'app'::regnamespace"
    with psycopg.connect(database_url) as conn:
        before = conn.execute(parts).fetchone()
        conn.execute((ROOT / "supabase" / "rollback" / name).read_bytes())
        after = conn.execute(parts).fetchone()
        assert before and after and before[0] - after[0] == 6
        conn.execute((ROOT / "supabase" / "migrations" / name).read_bytes())
        assert conn.execute(parts).fetchone() == before
        conn.rollback()
