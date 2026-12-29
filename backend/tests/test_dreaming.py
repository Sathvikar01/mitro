"""Memory that grows while the reader is away: it reads, compares and links, and changes nothing."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
import pytest
from conftest import FakeSarvam, FakeTelegram, Reader
from fastapi.testclient import TestClient
from pydantic import SecretStr
from test_memory import PROMISE, block, catch_up, memories, read_session, say, texts
from test_review import QUOTES, THREAT, everything, rows, suggest

SEA = "The sea is a promise that nobody keeps."
THREAD = suggest(
    "The lamp feels like a promise",
    "sea is a promise that nobody keeps",
    kind="REPEAT",
    reason="Both read a thing in the story as a promise.",
)
CHANGE = suggest(*QUOTES)


@pytest.fixture(autouse=True)
def schedule(app_client: TestClient, sql: Any) -> Any:
    """Only the secret of the schedule. No bot is set up."""
    # The readers of earlier tests had their turn.
    sql(
        "insert into dream_turns (reader_id) select id from profiles"
        " on conflict (reader_id) do update set claimed_at = clock_timestamp()"
    )
    settings = app_client.app.state.settings  # type: ignore[attr-defined]
    settings.cron_secret = SecretStr("cron")
    return settings


@pytest.fixture
def book(reader: Reader) -> str:
    return reader.import_story()


@pytest.fixture
def two_books(
    reader: Reader, sarvam: FakeSarvam, book: str, shared_book: str
) -> list[dict[str, Any]]:
    """A thought in each of two books. No review has compared them."""
    settings = reader.client.app.state.sarvam.settings  # type: ignore[attr-defined]
    settings.memory_review_enabled = False
    sarvam.chat = [block(), block("Sees the sea as a broken promise.", quote="sea is a promise")]
    read_session(reader, book, PROMISE)
    read_session(reader, shared_book, SEA)
    settings.memory_review_enabled = True
    return memories(reader)


def tick(reader: Reader) -> dict[str, int]:
    response = reader.client.post(
        "/api/v1/companion/tick", headers={"authorization": "Bearer cron"}
    )
    assert response.is_success, response.text
    return response.json()


def walk_away(reader: Reader, sql: Any, *books: tuple[str, str]) -> None:
    """The reader writes, and closes the page without an end of the session."""
    for book, words in books:
        say(reader, words, reader.open(book), book)
    leave(reader, sql)


def leave(reader: Reader, sql: Any) -> None:
    """The last reading was an hour ago. An open session stays open."""
    sql(
        "update reading_sessions set started_at = now() - interval '2 hours',"
        " last_activity_at = now() - interval '1 hour',"
        " ended_at = case when ended_at is not null then now() - interval '1 hour' end"
        " where reader_id = %s",
        reader.id,
    )


def links(sql: Any, reader: Reader) -> list[tuple[str, str]]:
    return [(s["kind"], s["reason"]) for s in rows(sql, reader, "memory_suggestions")]


# While the reader is away -----------------------------------------------------------------------


def test_words_of_a_reader_who_left_become_memories_and_a_thread(
    reader: Reader, sarvam: FakeSarvam, book: str, shared_book: str, sql: Any
) -> None:
    walk_away(reader, sql, (book, PROMISE), (shared_book, SEA))
    sarvam.chat = [block(), block("Sees the sea as a broken promise.", quote="sea is a promise")]
    sarvam.review = [THREAD]
    assert tick(reader) == {"sent": 0, "failed": 0, "dreams": 1}
    found = sql("select text from memories where reader_id = %s", reader.id)
    assert len(found) == 2
    assert links(sql, reader) == [("repeat", "Both read a thing in the story as a promise.")]
    (run,) = rows(sql, reader, "memory_reviews")
    assert run["book_id"] is None and run["status"] == "done"
    ends = sql("select end_reason from reading_sessions where reader_id = %s", reader.id)
    assert {row["end_reason"] for row in ends} == {"inactive"}
    # The next call finds nothing to do, and pays for nothing.
    calls = len(sarvam.requests)
    assert tick(reader)["dreams"] == 0 and len(sarvam.requests) == calls


def test_a_reader_who_still_reads_or_said_no_is_left_alone(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    say(reader, PROMISE, reader.open(book), book)
    assert tick(reader)["dreams"] == 0  # They were here a moment ago.
    leave(reader, sql)
    assert reader.ok("GET", "/companion/settings")["dreams_enabled"] is True
    off = reader.ok("PATCH", "/companion/settings", json={"dreams_enabled": False})
    assert off["dreams_enabled"] is False
    assert tick(reader)["dreams"] == 0 and sarvam.prompts == []
    reader.ok("PATCH", "/companion/settings", json={"dreams_enabled": True})
    sarvam.chat = [block()]
    assert tick(reader)["dreams"] == 1


def test_words_without_memory_are_never_read(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    quiet = str(uuid.uuid4())
    body = {"session_id": quiet, "without_memory": True}
    reader.ok("POST", f"/books/{book}/sessions", json=body)
    say(reader, "The accordion is sad.", quiet, book)
    leave(reader, sql)
    assert tick(reader)["dreams"] == 0
    walk_away(reader, sql, (book, PROMISE))
    sarvam.chat = [block()]
    assert tick(reader)["dreams"] == 1
    assert "accordion" not in str(sarvam.requests)


def test_two_calls_at_once_dream_once(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    walk_away(reader, sql, (book, PROMISE))
    sarvam.chat = [block()]
    with ThreadPoolExecutor(2) as pool:
        counts = [call.result()["dreams"] for call in [pool.submit(tick, reader) for _ in "ab"]]
    assert sorted(counts) == [0, 1]
    assert len(sarvam.prompts) == 1


def test_one_broken_dream_does_not_stop_the_next_reader(
    reader: Reader,
    new_reader: Callable[[], Reader],
    sarvam: FakeSarvam,
    book: str,
    sql: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    from mitro.memory import center, schedule

    other = new_reader()
    walk_away(reader, sql, (book, PROMISE))
    walk_away(other, sql, (other.import_story(), PROMISE))
    sarvam.chat = [block()]
    real, broken = center.dream, []

    async def breaks_first(db: Any, client: Any, reader_id: uuid.UUID) -> None:
        if not broken:
            broken.append(reader_id)
            raise RuntimeError(PROMISE)
        await real(db, client, reader_id)

    monkeypatch.setattr(schedule.center, "dream", breaks_first)
    assert tick(reader)["dreams"] == 1
    (made,) = sql("select reader_id from memories where reader_id = any(%s)", [reader.id, other.id])
    assert made["reader_id"] != broken[0]
    assert "a dream stopped: RuntimeError" in caplog.text and "promise" not in caplog.text


def test_messages_come_first_and_a_dream_starts_only_with_time_left(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mitro.companion import routes

    walk_away(reader, sql, (book, PROMISE))
    monkeypatch.setattr(routes, "TICK_SECONDS", 10)
    assert tick(reader)["dreams"] == 0
    # The turn of the reader is not used up.
    monkeypatch.undo()
    sarvam.chat = [block()]
    assert tick(reader)["dreams"] == 1


def test_the_daily_limit_holds_for_dreams_too(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any, schedule: Any
) -> None:
    walk_away(reader, sql, (book, PROMISE))
    schedule.daily_spend_limit_inr = 0
    tick(reader)
    assert sarvam.prompts == [] and texts(reader) == []


def test_the_end_of_a_session_compares_too(
    reader: Reader, sarvam: FakeSarvam, book: str, telegram: FakeTelegram, sql: Any
) -> None:
    sarvam.chat = [block(), block("Sees the lamp as a threat.", quote="the lamp is a plain threat")]
    sarvam.review = [CHANGE]
    read_session(reader, book, PROMISE)
    assert sarvam.reviews == []  # Nothing to compare with yet.
    read_session(reader, book, THREAT)
    assert [kind for kind, _ in links(sql, reader)] == ["conflict"]


# Across books -----------------------------------------------------------------------------------


@pytest.mark.usefixtures("two_books")
def test_a_thread_across_books_changes_no_memory(
    reader: Reader, sarvam: FakeSarvam, sql: Any
) -> None:
    before = everything(sql, reader)
    sarvam.review = [THREAD]
    catch_up(reader)
    assert everything(sql, reader) == before
    (prompt,) = sarvam.reviews
    assert prompt.count('book="') == 2 and 'book="The Lamp of Hampi"' in prompt
    assert [kind for kind, _ in links(sql, reader)] == ["repeat"]
    catch_up(reader)
    assert len(sarvam.reviews) == 1  # Nothing is new, so nothing is paid.


@pytest.mark.usefixtures("two_books")
def test_a_review_across_books_reads_what_a_review_of_one_book_has_read(
    reader: Reader, sarvam: FakeSarvam, sql: Any
) -> None:
    """The two kinds of review are counted apart."""
    sql(
        "insert into memory_reviews (reader_id, book_id, status, read_ids, started_at)"
        " select reader_id, book_id, 'done', array_agg(id), clock_timestamp() from memories"
        " where reader_id = %s group by reader_id, book_id",
        reader.id,
    )
    sarvam.review = [THREAD]
    catch_up(reader)
    assert len(links(sql, reader)) == 1


@pytest.mark.parametrize("kind", ["CONFLICT", "DUPLICATE"])
@pytest.mark.usefixtures("two_books")
def test_books_do_not_contradict_each_other(
    reader: Reader, sarvam: FakeSarvam, sql: Any, kind: str
) -> None:
    reason = "The earlier note trusts a promise, and the later one does not."
    quotes = ("The lamp feels like a promise", "sea is a promise that nobody keeps")
    sarvam.review = [suggest(*quotes, kind=kind, reason=reason)]
    catch_up(reader)
    assert [run["rejected"] for run in rows(sql, reader, "memory_reviews")] == [1]
    assert links(sql, reader) == []


def test_a_thought_about_unread_pages_stays_out_of_the_comparison(
    reader: Reader, sarvam: FakeSarvam, two_books: list[dict[str, Any]], book: str, sql: Any
) -> None:
    last = reader.passages(book)[-1]["id"]
    event = next(m for m in two_books if m["text"].startswith("Sees the lamp"))["evidence"][0]
    sql("set session_replication_role = replica")  # The app never writes such an event.
    sql("update reader_events set passage_id = %s where event_id = %s", last, event["event_id"])
    sql("set session_replication_role = origin")
    catch_up(reader)
    assert sarvam.reviews == []


# The reason must be true ------------------------------------------------------------------------


@pytest.mark.usefixtures("two_books")
def test_a_reason_that_the_words_do_not_show_is_refused(
    reader: Reader, sarvam: FakeSarvam, sql: Any
) -> None:
    sarvam.review = [THREAD]
    sarvam.shared = "D1 | a | adds a reason | NOT"
    catch_up(reader)
    (asked,) = sarvam.joined
    assert asked.count("<note ref=") == 2  # Each note stands alone.
    assert PROMISE in asked and SEA in asked and "Both read a thing" in asked
    (run,) = rows(sql, reader, "memory_reviews")
    assert (run["status"], run["suggested"], run["rejected"]) == ("done", 0, 1)
    assert links(sql, reader) == []


@pytest.mark.usefixtures("two_books")
def test_without_the_check_nothing_is_saved_and_a_later_visit_tries_again(
    reader: Reader, sarvam: FakeSarvam, sql: Any
) -> None:
    sarvam.review = [THREAD, THREAD]
    sarvam.shared = httpx.Response(401, json={})
    catch_up(reader)
    assert [run["status"] for run in rows(sql, reader, "memory_reviews")] == ["failed"]
    assert links(sql, reader) == []
    sarvam.shared = None
    catch_up(reader)
    assert len(links(sql, reader)) == 1


# What the reader decides ------------------------------------------------------------------------


@pytest.mark.usefixtures("two_books")
def test_a_dismissed_thread_never_returns(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.review = [THREAD]
    catch_up(reader)
    sql("update memory_suggestions set dismissed_at = now() where reader_id = %s", reader.id)
    # Another thought makes a new review, and the model puts the same two into a larger thread.
    sarvam.chat = [block("Sees the letter as a promise.", quote="The letter is a promise too")]
    more = suggest(
        "The lamp feels like a promise",
        "sea is a promise that nobody keeps",
        "The letter is a promise too",
        kind="REPEAT",
        reason="All read a thing in the story as a promise.",
    )
    sarvam.review = ["NONE", more]
    read_session(reader, book, "The letter is a promise too.")
    assert len(sarvam.reviews) == 3
    assert len(links(sql, reader)) == 1  # Only the dismissed one.


def test_a_deleted_statement_takes_the_thread_with_it(
    reader: Reader, sarvam: FakeSarvam, two_books: list[dict[str, Any]], sql: Any
) -> None:
    sarvam.review = [THREAD]
    catch_up(reader)
    assert len(links(sql, reader)) == 1
    reader.ok("DELETE", f"/events/{two_books[0]['evidence'][0]['event_id']}")
    assert links(sql, reader) == []
