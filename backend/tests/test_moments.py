"""Moments: an earlier thought comes back at the page where it belongs, and nowhere else."""

from __future__ import annotations

import re
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
import psycopg
import pytest
from conftest import STORY, FakeSarvam, Reader
from test_insights import connect, remember
from test_memory import as_role, say

from mitro.memory import moments, recall

WHO = "Who wrote the torn letter to Meera?"
QUOTE = "Basava confessed that he had written the letter himself"
LAST = 9  # The last passage of the story. The confession is passage 8.


def verdict(words: str, relation: str = "ANSWERS", quote: str = QUOTE) -> Callable[[str], str]:
    """A reply that chooses the note with these words, whatever ref it got."""

    def write(prompt: str) -> str:
        refs = re.findall(r'<note ref="(M\d+)">\n(.*?)\n', prompt)
        lines = [f"{ref} | a | b | {relation if words in text else 'NO'}" for ref, text in refs]
        return "\n".join([*lines, f"QUOTE P1: {quote}"])

    return write


def go(reader: Reader, book: str, seq: int) -> str:
    """A new session that reads up to this passage."""
    session = reader.open(book)
    passage = next(p for p in reader.passages(book) if p["seq"] == seq)
    reader.move(book, passage["id"], session_id=session)
    return session


def moment(reader: Reader, book: str, seq: int, session: str) -> dict[str, Any] | None:
    body = {"seq": seq, "session_id": session}
    return reader.ok("POST", f"/books/{book}/moments", json=body)["moment"]


def looks(sql: Any, reader: Reader) -> list[tuple[int, str | None]]:
    rows = sql(
        "select seq, relation from memory_moments where reader_id = %s order by created_at",
        reader.id,
    )
    return [(row["seq"], row["relation"]) for row in rows]


@pytest.fixture
def book(reader: Reader) -> str:
    book = reader.import_story()
    go(reader, book, 5)
    return book


@pytest.fixture
def asked(reader: Reader, book: str, sql: Any) -> str:
    """The reader wondered about the letter, in an earlier session."""
    return remember(sql, reader, book, WHO)


@pytest.fixture
def here(reader: Reader, book: str, asked: str) -> str:
    return go(reader, book, LAST)


def test_a_later_page_answers_a_question(
    reader: Reader, sarvam: FakeSarvam, book: str, asked: str, here: str, sql: Any
) -> None:
    sarvam.moment = verdict(WHO)
    found = moment(reader, book, LAST, here)
    assert found is not None
    assert set(found) == {"id", "relation", "seq", "passage_id", "quote", "page"}
    assert (found["relation"], found["seq"], found["quote"]) == ("answers", LAST, QUOTE)
    page = reader.passages(book)[7]
    assert found["passage_id"] == page["id"] and QUOTE in page["content"]
    assert (found["page"]["memory_id"], found["page"]["words"]) == (asked, WHO)
    # The same place again gives the same moment, and nothing is paid.
    assert moment(reader, book, LAST, here) == found
    assert len(sarvam.looks) == 2  # A moment needs the same verdict two times.
    assert looks(sql, reader) == [(LAST, "answers")]
    paid = sql("select prompt_version from model_calls where reader_id = %s and service = 'chat'",
               reader.id)  # fmt: skip
    assert [row["prompt_version"] for row in paid] == ["moment_v1"] * 2


@pytest.mark.parametrize(
    ("text", "shown"),
    [("Wonders who wrote the torn letter to Meera.", True),
     ("Thinks the torn letter to Meera is sad.", False)],
)  # fmt: skip
def test_a_question_does_not_need_its_mark(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any, text: str, shown: bool
) -> None:
    """Found in the first live run: "I wonder if she ever will." had its answer, and it was lost."""
    words = "The torn letter to Meera. I wonder who wrote it."
    remember(sql, reader, book, words, text=text)
    sarvam.moment = verdict(words)
    assert (moment(reader, book, LAST, go(reader, book, LAST)) is not None) == shown
    assert len(sarvam.looks) == (2 if shown else 1)


def test_a_verdict_that_does_not_come_back_is_no_moment(
    reader: Reader, sarvam: FakeSarvam, book: str, asked: str, here: str, sql: Any
) -> None:
    said = iter([verdict(WHO), lambda prompt: "M1 | a | b | NO"])
    sarvam.moment = lambda prompt: next(said)(prompt)
    assert moment(reader, book, LAST, here) is None
    assert len(sarvam.looks) == 2 and looks(sql, reader) == [(LAST, None)]


def test_a_long_exact_quote_keeps_the_clauses_that_belong_to_the_note() -> None:
    long = (
        "Then she went to work nibbling at the mushroom (she had kept a piece of it in her pocket)"
        " till she was about a foot high: then she walked down the little passage: and then—she"
        " found herself at last in the beautiful garden, among the bright flower-beds."
    )
    note = "Alice wants to get into the garden. I wonder if she ever will."
    short = moments.exact(long, long, note)
    assert short in long and "beautiful garden" in short and len(short.split()) <= 25
    assert moments.exact("word " * 30, "word " * 40, "word") == ""  # No clause is short enough.


def test_a_quote_joined_from_two_parts_keeps_the_part_that_is_in_the_book() -> None:
    text = "It’s all her fancy, that: they never executes nobody, you know. We shall go. Come on!"
    said = "they never executes nobody, you know. Come on!"
    assert moments.exact(said, text, "She will kill somebody.").startswith("they never executes")
    assert moments.exact("she kills them all, you know. Come on!", text, "She kills.") == ""


def test_the_call_has_only_what_was_read_and_the_own_words(
    reader: Reader, sarvam: FakeSarvam, book: str, asked: str
) -> None:
    session = go(reader, book, 8)
    assert moment(reader, book, 8, session) is None
    (prompt,) = sarvam.looks
    assert QUOTE in prompt and "grandfather" not in prompt
    assert WHO in prompt and "Thinks:" not in prompt


def test_no_moment_is_the_usual_reply_and_the_place_is_paid_once(
    reader: Reader, sarvam: FakeSarvam, book: str, here: str, sql: Any
) -> None:
    for seq in (LAST, LAST, LAST - 2):
        assert moment(reader, book, seq, here) is None
    assert len(sarvam.looks) == 1 and looks(sql, reader) == [(LAST, None)]


@pytest.mark.parametrize(
    "answer",
    [
        verdict(WHO, quote="Basava said that he never wrote any letter"),  # Not in the book.
        verdict(WHO, quote="the letter himself"),  # Too short to show anything.
        verdict(WHO, quote="Meera found a torn letter under the lamp"),  # Read before the question.
        f"M1 | a | b | ANSWERS\nM1 | a | b | ECHOES\nQUOTE P1: {QUOTE}",
        "M7 | a | b | ANSWERS\nQUOTE P1: " + QUOTE,
        "M1 | a | b | ANSWERS",
        "NONE",
        "Yes, this fits very well.",
    ],
)
def test_a_reply_without_proof_is_no_moment(
    reader: Reader, sarvam: FakeSarvam, book: str, here: str, sql: Any, answer: Any
) -> None:
    sarvam.moment = answer
    assert moment(reader, book, LAST, here) is None
    assert len(sarvam.looks) == 1 and looks(sql, reader) == [(LAST, None)]


def test_only_a_question_gets_an_answer(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    words = "A stranger wrote the torn letter."
    remember(sql, reader, book, words)
    session = go(reader, book, LAST)
    sarvam.moment = verdict(words)
    assert moment(reader, book, LAST, session) is None
    sql("delete from memory_moments where reader_id = %s", reader.id)
    sarvam.moment = verdict(words, "AGAINST")
    found = moment(reader, book, LAST, session)
    assert found is not None and found["relation"] == "against"


def test_a_thought_about_another_book_comes_back(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    other = reader.import_story(STORY.replace("Hampi", "Badami").replace("parrot", "crow"))
    reader.open(other)
    words = "A man hides that he wrote the letter himself."
    memory = remember(sql, reader, other, words)
    session = go(reader, book, LAST)
    sarvam.moment = verdict(words, "ECHOES")
    found = moment(reader, book, LAST, session)
    assert found is not None
    assert (found["page"]["memory_id"], found["page"]["book_id"]) == (memory, other)
    assert found["page"]["book_title"] == "The Lamp of Badami"


def test_a_thought_of_this_session_does_not_come_back_at_once(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    session = reader.open(book)
    remember(sql, reader, book, WHO)
    reader.move(book, reader.passages(book)[LAST - 1]["id"], session_id=session)
    assert moment(reader, book, LAST, session) is None
    assert sarvam.looks == [] and looks(sql, reader) == []


@pytest.mark.parametrize("gone", ["retracted", "deleted", "changed", "waiting"])
def test_a_thought_that_does_not_count_any_more_never_comes(
    reader: Reader, sarvam: FakeSarvam, book: str, asked: str, sql: Any, gone: str
) -> None:
    if gone == "retracted":
        reader.ok("POST", f"/memories/{asked}/retraction")
    elif gone == "deleted":
        reader.ok("DELETE", f"/memories/{asked}")
    elif gone == "changed":
        now = remember(sql, reader, book, "I know now who wrote the torn letter.")
        connect(sql, reader, "conflict", asked, now)
    else:  # No run has read the newer words yet.
        say(reader, "I was wrong about the torn letter to Meera.", None, book)
    session = go(reader, book, LAST)
    sarvam.moment = verdict(WHO)
    assert moment(reader, book, LAST, session) is None
    assert all(WHO not in prompt for prompt in sarvam.looks)


def test_a_dismissed_thought_does_not_come_back(
    reader: Reader, sarvam: FakeSarvam, book: str, here: str, sql: Any
) -> None:
    sarvam.moment = verdict(WHO)
    found = moment(reader, book, LAST, here)
    assert found is not None
    path = f"/moments/{found['id']}/dismissal"
    assert [reader.request("POST", path).status_code for _ in range(2)] == [204, 204]
    assert moment(reader, book, LAST, here) is None
    # Not after a month and with a free place either.
    sql(
        "update memory_moments set seq = 1, session_id = null,"
        " created_at = now() - interval '40 days' where reader_id = %s",
        reader.id,
    )
    assert moment(reader, book, LAST, here) is None and len(sarvam.looks) == 2


def test_a_shown_thought_rests_for_two_weeks(
    reader: Reader, sarvam: FakeSarvam, book: str, here: str, sql: Any
) -> None:
    sarvam.moment = verdict(WHO)
    assert moment(reader, book, LAST, here)
    free = "update memory_moments set seq = 1, created_at = now() - make_interval(days => %s)"
    sql(f"{free} where reader_id = %s", 13, reader.id)
    assert moment(reader, book, LAST, here) is None
    sql(f"{free} where reader_id = %s", 15, reader.id)
    assert moment(reader, book, LAST, here)


@pytest.mark.parametrize(("paid", "shown"), [(moments.MAX_LOOKS, 0), (0, moments.MAX_MOMENTS)])
def test_a_session_has_few_looks_and_fewer_moments(
    reader: Reader, sarvam: FakeSarvam, book: str, here: str, sql: Any, paid: int, shown: int
) -> None:
    other = remember(sql, reader, book, "The parrot on the wall is alone.")
    for _ in range(paid):
        sql(
            "insert into memory_moments (reader_id, book_id, session_id, seq)"
            " values (%s, %s, %s, 1)",
            reader.id, book, here,
        )  # fmt: skip
    for _ in range(shown):
        sql(
            "insert into memory_moments (reader_id, book_id, session_id, seq, memory_id,"
            " passage_id, relation, quote) select %s, %s, %s, 1, %s, id, 'echoes', 'the lamp'"
            " from passages where book_id = %s and seq = 2",
            reader.id, book, here, other, book,
        )  # fmt: skip
    sarvam.moment = verdict(WHO)
    assert moment(reader, book, LAST, here) is None and sarvam.looks == []
    assert moment(reader, book, LAST, go(reader, book, LAST))  # A new session.


def test_without_memory_and_ahead_of_the_place_nothing_is_asked(
    reader: Reader, sarvam: FakeSarvam, book: str, asked: str
) -> None:
    sarvam.moment = verdict(WHO)
    session = go(reader, book, 6)
    assert moment(reader, book, LAST, session) is None  # Not reached.
    assert moment(reader, book, 6, str(uuid.uuid4())) is None  # An unknown session.
    session = go(reader, book, LAST)
    off = {**reader.headers, "x-mitro-memory": "off"}
    body = {"seq": LAST, "session_id": session}
    path = f"/api/v1/books/{book}/moments"
    assert reader.client.post(path, headers=off, json=body).json() == {"moment": None}
    quiet = str(uuid.uuid4())
    start = {"session_id": quiet, "without_memory": True}
    reader.ok("POST", f"/books/{book}/sessions", json=start)
    assert moment(reader, book, LAST, quiet) is None
    assert sarvam.looks == []


def test_a_far_thought_costs_nothing(
    reader: Reader, sarvam: FakeSarvam, book: str, here: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(recall, "MIN_SIMILARITY", 0.999)
    assert moment(reader, book, LAST, here) is None and sarvam.looks == []


def test_a_failure_gives_nothing_and_leaves_the_place_free(
    reader: Reader, sarvam: FakeSarvam, book: str, here: str, sql: Any
) -> None:
    sarvam.moment = httpx.Response(400, json={"error": {"code": "bad"}})
    assert moment(reader, book, LAST, here) is None
    assert looks(sql, reader) == []
    assert sql("select 1 from model_calls where reader_id = %s and status = 'error'", reader.id)
    sarvam.moment = verdict(WHO)
    assert moment(reader, book, LAST, here)


def test_the_limit_for_paid_calls_is_no_error(
    reader: Reader, sarvam: FakeSarvam, book: str, here: str, sql: Any
) -> None:
    reader.client.app.state.sarvam.settings.minute_call_limit = 0  # type: ignore[attr-defined]
    assert moment(reader, book, LAST, here) is None
    assert sarvam.looks == [] and looks(sql, reader) == []


def test_two_requests_at_once_pay_once(
    reader: Reader, sarvam: FakeSarvam, book: str, here: str, sql: Any
) -> None:
    def slow(prompt: str) -> str:
        time.sleep(0.3)
        return verdict(WHO)(prompt)

    sarvam.moment = slow
    with ThreadPoolExecutor(2) as pool:
        both = list(pool.map(lambda _: moment(reader, book, LAST, here), range(2)))
    assert any(both) and len(sarvam.looks) == 2 and len(looks(sql, reader)) == 1


def test_a_thought_deleted_during_the_call_is_not_shown(
    reader: Reader, sarvam: FakeSarvam, book: str, asked: str, here: str, sql: Any
) -> None:
    def write(prompt: str) -> str:
        sql("update memories set status = 'retracted' where id = %s", asked)
        return verdict(WHO)(prompt)

    sarvam.moment = write
    assert moment(reader, book, LAST, here) is None
    assert looks(sql, reader) == [(LAST, None)]


def test_a_moment_goes_with_its_thought_and_with_the_history(
    reader: Reader, sarvam: FakeSarvam, book: str, asked: str, here: str, sql: Any
) -> None:
    sarvam.moment = verdict(WHO)
    assert moment(reader, book, LAST, here)
    reader.ok("POST", f"/memories/{asked}/retraction")
    assert moment(reader, book, LAST, here) is None
    reader.ok("DELETE", f"/history?book_id={book}")
    assert looks(sql, reader) == []


def test_another_reader_reaches_nothing(
    new_reader: Callable[[], Reader],
    reader: Reader,
    sarvam: FakeSarvam,
    book: str,
    asked: str,
    here: str,
    database_url: str,
) -> None:
    sarvam.moment = verdict(WHO)
    found = moment(reader, book, LAST, here)
    assert found is not None
    stranger = new_reader()
    body = {"seq": LAST, "session_id": here}
    assert stranger.request("POST", f"/books/{book}/moments", json=body).status_code == 404
    assert stranger.request("POST", f"/moments/{found['id']}/dismissal").status_code == 404
    write = (
        "insert into memory_moments (reader_id, book_id, seq, memory_id, passage_id, relation,"
        " quote) values (%s, %s, 1, %s, %s, 'echoes', 'the lamp')"
    )
    with psycopg.connect(database_url) as conn:
        as_role(conn, "authenticated", stranger.id)
        assert conn.execute("select count(*) from memory_moments").fetchone() == (0,)
    with psycopg.connect(database_url) as conn:
        as_role(conn, "memory_writer", stranger.id)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(write, (stranger.id, book, asked, found["passage_id"]))
