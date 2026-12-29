"""What is left after the reader deletes something: only what other words of the reader prove."""

from __future__ import annotations

import random
import re
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

import psycopg
import pytest

from tests.conftest import ROOT, FakeSarvam, Reader
from tests.test_memory import (
    PROMISE,
    block,
    catch_up,
    correct,
    memories,
    prefer,
    read_session,
    reasons,
    say,
    texts,
)
from tests.test_review import SCHEMA

Id = uuid.UUID
WARNS = "The lamp is a warning to me now."
QUIET = "The street is too quiet for me."


@pytest.fixture
def book(reader: Reader) -> str:
    return reader.import_story()


# Generated histories ----------------------------------------------------------------------------
@dataclass
class Version:
    id: Id
    text: str
    words: set[Id]
    support: set[Id] = field(default_factory=set)
    named: set[Id] = field(default_factory=set)
    status: str = "active"
    by: str | None = None
    closers: set[Id] = field(default_factory=set)

    @property
    def all(self) -> set[Id]:
        return self.words | self.support | self.named


class World:
    """One reader with chains of memories. It writes the rows as memory/writer.py does."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self.conn = conn
        self.reader = uuid.uuid4()
        self.chains: list[list[Version]] = []
        self.words: list[Id] = []
        conn.execute(
            "insert into auth.users (id, email) values (%s, %s)",
            (self.reader, f"{self.reader}@example.test"),
        )

    def said(self, kind: str = "REFLECTION_RECORDED") -> Id:
        event = uuid.uuid4()
        self.conn.execute(
            "insert into reader_events (event_id, reader_id, event_type, author, payload,"
            " idempotency_key) values (%s, %s, %s, 'reader', '{\"text\": \"words\"}', %s)",
            (event, self.reader, kind, event.hex),
        )
        if kind != "MEMORY_CORRECTED":
            self.words.append(event)
        return event

    def _name(self, version: Version, events: set[Id]) -> None:
        version.named |= events
        self.conn.execute(
            "insert into memory_checkpoints as c (event_id, reader_id, memory_ids)"
            " select e, %s, array[%s::uuid] from unnest(%s::uuid[]) as e"
            " on conflict (event_id) do update"
            " set memory_ids = c.memory_ids || excluded.memory_ids",
            (self.reader, version.id, list(events)),
        )

    def _insert(self, words: set[Id], older: Version | None = None) -> Version:
        made = Version(uuid.uuid4(), f"Thought {uuid.uuid4().hex}", words)
        self.conn.execute(
            "insert into memories (id, reader_id, kind, text, event_ids, supersedes_id)"
            " values (%s, %s, 'semantic', %s, %s, %s)",
            (made.id, self.reader, made.text, list(words), older.id if older else None),
        )
        return made

    def close(self, version: Version, status: str, closers: set[Id] | None = None) -> None:
        version.status, version.by = status, "run" if closers else "reader"
        version.closers = closers or set()
        self.conn.execute(
            "update memories set status = %s, closed_by = %s, closed_event_ids = %s,"
            " closed_said_at = case when %s::uuid[] is not null then now() end where id = %s",
            (status, version.by, *[list(closers or []) or None] * 2, version.id),
        )

    def add(self, words: set[Id]) -> list[Version]:
        made = self._insert(words)
        self._name(made, words)
        self.chains.append([made])
        return self.chains[-1]

    def update(self, chain: list[Version], closers: set[Id]) -> None:
        old = chain[-1]
        self.close(old, "superseded", closers)
        chain.append(self._insert(closers | old.words | old.support, old))
        self._name(chain[-1], closers)

    def correct(self, chain: list[Version]) -> None:
        self.close(chain[-1], "superseded")
        chain.append(self._insert({self.said("MEMORY_CORRECTED")}, chain[-1]))

    def support(self, chain: list[Version], events: set[Id], linked: bool = True) -> None:
        version = chain[-1]
        events = events - version.words
        if linked:
            version.support |= events
            for event in events:
                self.conn.execute(
                    "insert into memory_support (memory_id, event_id, reader_id)"
                    " values (%s, %s, %s) on conflict do nothing",
                    (version.id, event, self.reader),
                )
        self._name(version, events)

    def retract(self, chain: list[Version], closers: set[Id]) -> None:
        self.close(chain[-1], "retracted", closers)
        if closers:
            self._name(chain[-1], closers)

    def delete(self, events: set[Id]) -> None:
        self.conn.execute(
            "delete from reader_events where event_id = any(%s) and reader_id = %s",
            (list(events), self.reader),
        )

    def state(self) -> dict[str, Any]:
        rows = self.conn.execute(
            "select id, status from memories where reader_id = %s", (self.reader,)
        ).fetchall()
        read = self.conn.execute(
            "select event_id from memory_checkpoints where reader_id = %s", (self.reader,)
        ).fetchall()
        there = self.conn.execute(
            "select event_id from reader_events where reader_id = %s"
            " and event_type <> 'MEMORY_CORRECTED'",
            (self.reader,),
        ).fetchall()
        return {
            "there": {r[0] for r in rows},
            "active": {r[0] for r in rows if r[1] == "active"},
            "unread": {r[0] for r in there} - {r[0] for r in read},
        }

    def expected(self, gone: set[Id]) -> dict[str, Any]:
        """The rule in plain words, worked out chain by chain, without the database."""
        there: set[Id] = set()
        active: set[Id] = set()
        again: set[Id] = set()
        ended: set[Id] = set()
        for chain in self.chains:
            there |= {v.id for v in chain if not v.words & gone}
            # Only the versions after the last correction can be in use.
            start = max((n + 1 for n, v in enumerate(chain[:-1]) if v.by == "reader"), default=0)
            for old in chain[:start]:
                ended |= old.all
            part, tip = chain[start:], chain[-1]
            if tip.by == "reader":
                for old in part:
                    ended |= old.all
                continue
            left = [v for v in part if not v.words & gone]
            tip_closers = tip.closers - gone
            if len(left) < len(part) and not tip_closers:
                for old in part:
                    if old not in left:
                        again |= old.all - (left[-1].all if left else set())
            if left:
                last = left[-1]
                if not (last.closers - gone) and not tip_closers:
                    active.add(last.id)
        return {"there": there, "active": active, "unread": again - ended - gone}


def make_world(conn: psycopg.Connection, seed: int) -> World:
    """Two to four chains. Some share a statement, and each ends in one of five ways."""
    dice = random.Random(seed)
    world = World(conn)

    def some(most: int) -> set[Id]:
        return {
            dice.choice(world.words) if world.words and dice.random() < 0.15 else world.said()
            for _ in range(dice.randint(1, most))
        }

    for _ in range(dice.randint(2, 4)):
        chain = world.add(some(3))
        for _ in range(dice.randint(0, 4)):
            step = dice.random()
            if step < 0.55:
                world.update(chain, some(2))
            elif step < 0.85:
                world.support(chain, some(2), linked=dice.random() < 0.7)
            else:
                world.correct(chain)
        end = dice.random()
        if end < 0.2:
            world.retract(chain, set())
        elif end < 0.4:
            world.retract(chain, some(2))
    return world


@pytest.fixture
def owner(database_url: str) -> Iterator[psycopg.Connection]:
    with psycopg.connect(database_url) as conn:
        yield conn
        conn.rollback()


@pytest.mark.parametrize("seed", [*range(60), 400])
def test_only_what_the_remaining_words_prove_is_left(owner: psycopg.Connection, seed: int) -> None:
    """One deletion, the same one event at a time in two orders, and all of it once more."""
    world = make_world(owner, seed)
    dice = random.Random(seed + 1000)
    before = world.state()
    assert before["active"] == world.expected(set())["active"] and not before["unread"]
    gone = set(dice.sample(world.words, dice.randint(1, max(1, len(world.words) // 2))))
    expected = world.expected(gone)

    with owner.transaction(force_rollback=True):
        world.delete(gone)
        found = world.state()
        assert found == expected
        leftovers = owner.execute(
            "select (select count(*) from memories where reader_id = %(r)s"
            "   and (event_ids && %(g)s or closed_by is null and status <> 'active'))"
            " + (select count(*) from memory_support where event_id = any(%(g)s))"
            " + (select count(*) from memory_checkpoints where event_id = any(%(g)s))",
            {"r": world.reader, "g": list(gone)},
        ).fetchone()
        assert leftovers == (0,)
        world.delete(gone)
        assert world.state() == found
    for _ in range(2):
        with owner.transaction(force_rollback=True):
            for event in dice.sample(sorted(gone), len(gone)):
                world.delete({event})
            one_by_one = world.state()
            assert one_by_one["there"] == expected["there"]
            # Step by step the database knows less about a chain. In doubt it leaves a memory out.
            assert one_by_one["active"] <= expected["active"]
            assert one_by_one["unread"] <= expected["unread"]


# Through the API --------------------------------------------------------------------------------
@pytest.fixture
def changed(reader: Reader, sarvam: FakeSarvam, book: str) -> tuple[str, str]:
    """A view, and the later words with which a run replaced it."""
    sarvam.chat = [block()]
    (first,) = read_session(reader, book, PROMISE)
    sarvam.chat = [
        block("Sees the lamp as a warning.", action="UPDATE M1", quote="The lamp is a warning")
    ]
    (second,) = read_session(reader, book, WARNS)
    assert texts(reader) == ["Sees the lamp as a warning."]
    return first, second


def test_the_older_view_is_in_use_again_without_the_newer_words(
    reader: Reader, sarvam: FakeSarvam, changed: tuple[str, str], sql: Any
) -> None:
    reader.ok("DELETE", f"/events/{changed[1]}")
    (one,) = memories(reader, None)
    assert (one["text"], one["status"]) == ("Sees the lamp as a promise.", "active")
    assert sql(
        "select closed_by, closed_said_at, closed_event_ids from memories where reader_id = %s",
        reader.id,
    ) == [{"closed_by": None, "closed_said_at": None, "closed_event_ids": None}]
    prompts = len(sarvam.prompts)
    assert catch_up(reader)["outcome"] == "idle" and len(sarvam.prompts) == prompts
    assert reader.request("DELETE", f"/events/{changed[1]}").status_code == 404


def test_the_newer_words_are_read_again_without_the_older_ones(
    reader: Reader, sarvam: FakeSarvam, changed: tuple[str, str]
) -> None:
    reader.ok("DELETE", f"/events/{changed[0]}")
    assert memories(reader, None) == []
    sarvam.chat = [block("Sees the lamp as a warning.", quote="The lamp is a warning")]
    assert catch_up(reader)["accepted"] == 1
    (one,) = memories(reader)
    assert [e["event_id"] for e in one["evidence"]] == [changed[1]]
    assert PROMISE not in sarvam.prompts[-1]


@pytest.mark.parametrize("wish", ["stop", "correct", "forget"])
def test_what_the_reader_ended_does_not_come_back(
    reader: Reader, sarvam: FakeSarvam, changed: tuple[str, str], wish: str
) -> None:
    (one,) = memories(reader)
    if wish == "stop":
        reader.ok("POST", f"/memories/{one['id']}/retraction")
    elif wish == "correct":
        assert correct(reader, one["id"], "The lamp is only a lamp.").status_code == 200
    else:
        reader.ok("DELETE", f"/memories/{one['id']}")
    before = texts(reader)
    prompts = len(sarvam.prompts)
    for event in reversed(changed):
        reader.ok("DELETE", f"/events/{event}")
        assert texts(reader) == before
        assert catch_up(reader)["outcome"] == "idle"
    assert len(sarvam.prompts) == prompts


def test_a_memory_that_only_deleted_words_took_back_is_in_use_again(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    sarvam.chat = [block()]
    read_session(reader, book, PROMISE)
    sarvam.chat = ["ACTION: RETRACT M1\nQUOTE E1: Forget what I said about the lamp\nEND"]
    (words,) = read_session(reader, book, "Forget what I said about the lamp.")
    assert texts(reader) == []
    reader.ok("DELETE", f"/events/{words}")
    assert texts(reader) == ["Sees the lamp as a promise."]


def test_the_reader_can_stop_what_a_run_already_took_back(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [block()]
    read_session(reader, book, PROMISE)
    (one,) = memories(reader)
    sarvam.chat = ["ACTION: RETRACT M1\nQUOTE E1: Forget what I said about the lamp\nEND"]
    (words,) = read_session(reader, book, "Forget what I said about the lamp.")
    reader.ok("POST", f"/memories/{one['id']}/retraction")
    assert sql("select closed_by from memories where reader_id = %s", reader.id) == [
        {"closed_by": "reader"}
    ]
    reader.ok("DELETE", f"/events/{words}")
    assert texts(reader) == []


def test_a_forgotten_memory_leaves_a_mark_without_its_words(
    reader: Reader, sarvam: FakeSarvam, changed: tuple[str, str], book: str, sql: Any
) -> None:
    (one,) = memories(reader)
    # A third statement stands behind this memory and behind another one.
    third = say(reader, "The lamp is a warning, and I like the river.", None, book)
    sarvam.chat = [
        block("Sees the lamp as a warning.", quote="The lamp is a warning").replace(
            "END", block("Likes the river.", quote="I like the river")
        )
    ]
    catch_up(reader)
    assert set(texts(reader)) == {"Sees the lamp as a warning.", "Likes the river."}
    reader.ok("DELETE", f"/memories/{one['id']}")
    marks = sql("select c.* from memory_checkpoints c where final and reader_id = %s", reader.id)
    assert {str(m["event_id"]) for m in marks} == {*changed, third}
    assert "lamp" not in str(marks)
    assert texts(reader) == ["Likes the river."]
    sql("delete from memories where text = 'Likes the river.' and reader_id = %s", reader.id)
    assert catch_up(reader)["outcome"] == "idle"


def test_the_deletion_of_a_highlight_reaches_the_memories_behind_it(
    reader: Reader, sarvam: FakeSarvam, changed: tuple[str, str], book: str
) -> None:
    passage = reader.passages(book)[0]
    mark = str(uuid.uuid4())
    reader.ok(
        "POST",
        f"/books/{book}/highlights",
        json={
            "id": mark,
            "passage_id": passage["id"],
            "start_offset": 0,
            "end_offset": 5,
            "note": "The lamp is plain brass.",
        },
    )

    def change(prompt: str) -> str:
        # The highlight and its note have the same time, so either can come first.
        event = re.search(r'id="(E\d)"[^>]*>[^<]*The lamp is plain brass', prompt)
        return block(
            "Sees the lamp as plain brass.",
            action="UPDATE M1",
            events=event[1] if event else "E1",
            quote="The lamp is plain brass",
        )

    sarvam.chat = [change]
    catch_up(reader)
    assert texts(reader) == ["Sees the lamp as plain brass."]
    reader.ok("DELETE", f"/highlights/{mark}")
    assert texts(reader) == ["Sees the lamp as a warning."]


@pytest.mark.parametrize("way", ["book", "history", "book history", "account"])
def test_a_large_deletion_leaves_nothing_of_the_reader(
    reader: Reader,
    new_reader: Callable[[], Reader],
    sarvam: FakeSarvam,
    changed: tuple[str, str],
    book: str,
    sql: Any,
    way: str,
) -> None:
    other = new_reader()
    theirs = other.import_story()
    sarvam.chat = [block()]
    read_session(other, theirs, PROMISE)
    if way == "book":
        reader.ok("DELETE", f"/books/{book}")
    elif way == "account":
        sql("delete from auth.users where id = %s", reader.id)
    else:
        reader.ok("DELETE", "/history" + (f"?book_id={book}" if "book" in way else ""))
    for table in ("memories", "memory_checkpoints", "memory_support", "memory_notes"):
        rows = sql(f"select count(*) as n from {table} where reader_id = %s", reader.id)
        assert rows == [{"n": 0}], table
    assert texts(other) == ["Sees the lamp as a promise."]


def test_a_large_history_is_deleted_in_one_step(owner: psycopg.Connection) -> None:
    """400 versions in 40 chains and 1,000 statements. A walk per row would take minutes."""
    world = World(owner)
    for _ in range(40):
        chain = world.add({world.said() for _ in range(5)})
        for _ in range(9):
            world.update(chain, {world.said(), world.said()})
    gone = {event for n, event in enumerate(world.words) if n % 3}
    expected = world.expected(gone)
    start = time.monotonic()
    world.delete(gone)
    assert time.monotonic() - start < 20
    assert world.state() == expected
    owner.execute("delete from auth.users where id = %s", (world.reader,))


def test_rows_from_before_the_contract_stay_closed(owner: psycopg.Connection) -> None:
    world = World(owner)
    chain = world.add({world.said()})
    closer = world.said()
    world.update(chain, {closer})
    owner.execute("set local session_replication_role = replica")
    owner.execute(
        "update memories set closed_by = null, closed_said_at = null, closed_event_ids = null"
        " where reader_id = %s",
        (world.reader,),
    )
    owner.execute("set local session_replication_role = origin")
    world.delete({closer})
    assert world.state() == {"there": {chain[0].id}, "active": set(), "unread": set()}


def test_only_a_deletion_opens_a_replaced_version(owner: psycopg.Connection) -> None:
    world = World(owner)
    chain = world.add({world.said()})
    world.update(chain, {world.said()})
    for change in (
        "status = 'active'",
        "closed_said_at = '2020-01-01'",
        "closed_event_ids = array[gen_random_uuid()]",
    ):
        with pytest.raises(psycopg.errors.CheckViolation), owner.transaction():
            owner.execute(f"update memories set {change} where id = %s", (chain[0].id,))


# No source is cut off ---------------------------------------------------------------------------
def test_a_new_version_names_every_source(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [block()]
    (first,) = read_session(reader, book, PROMISE)
    for turn in range(2):
        for n in range(24):
            say(reader, f"The lamp is a warning, {turn} {n}.", None, book)
        quotes = "\n".join(f"QUOTE E{i}: The lamp is a warning" for i in range(1, 25))
        sarvam.chat = [
            f"ACTION: UPDATE M1\nKIND: semantic\n{quotes}\nMEMORY: Fears the lamp {turn}.\nEND"
        ]
        assert catch_up(reader)["accepted"] == 1
    (row,) = sql(
        "select event_ids from memories where status = 'active' and reader_id = %s", reader.id
    )
    assert len(row["event_ids"]) == 49
    reader.ok("DELETE", f"/events/{first}")  # The oldest source. The limit of 40 cut it off.
    assert memories(reader, None) == []


def test_too_much_evidence_is_refused_and_not_cut(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mitro.memory import writer

    sarvam.chat = [block()]
    read_session(reader, book, PROMISE)
    monkeypatch.setattr(writer, "MAX_EVIDENCE", 1)
    sarvam.chat = [
        block("Sees the lamp as a warning.", action="UPDATE M1", quote="The lamp is a warning")
    ]
    read_session(reader, book, WARNS)
    assert texts(reader, None) == ["Sees the lamp as a promise."]
    assert memories(reader)[0]["status"] == "active"
    assert reasons(sql, reader) == ["too_much_evidence"]


# At the same time -------------------------------------------------------------------------------
def during_the_run(reader: Reader, sarvam: FakeSarvam, act: Callable[[], Any], reply: str) -> Any:
    """Start a run, act while the model answers, and let the run end.

    The false model stops the server too, so `act` goes to the database directly."""
    asked, go = threading.Event(), threading.Event()

    def slow(_: str) -> str:
        asked.set()
        go.wait(10)
        return reply

    sarvam.chat = [slow]
    with ThreadPoolExecutor(1) as pool:
        run = pool.submit(catch_up, reader)
        assert asked.wait(10)
        act()
        go.set()
        return run.result(30)


def test_words_deleted_while_a_run_reads_them_make_no_memory(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    gone, kept = say(reader, PROMISE, None, book), say(reader, QUIET, None, book)
    both = block().replace(
        "END", block("Finds it quiet.", events="E2", quote="The street is too quiet")
    )
    during_the_run(
        reader, sarvam, lambda: sql("delete from reader_events where event_id = %s", gone), both
    )
    sarvam.chat = [block("Finds it quiet.", quote="The street is too quiet")]
    catch_up(reader)
    assert texts(reader, None) == ["Finds it quiet."]
    assert sql(
        "select event_id::text as id from memory_checkpoints where reader_id = %s", reader.id
    ) == [{"id": kept}]


def test_a_memory_forgotten_while_a_run_changes_it_stays_forgotten(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    sarvam.chat = [block()]
    read_session(reader, book, PROMISE)
    (one,) = memories(reader)
    say(reader, WARNS, None, book)
    change = block("Sees a warning.", action="UPDATE M1", quote="The lamp is a warning")
    during_the_run(
        reader, sarvam, lambda: sql("delete from memories where id = %s", one["id"]), change
    )
    assert "Sees the lamp as a promise." not in texts(reader, None)


@pytest.mark.parametrize("turn", range(6))
def test_changes_at_the_same_moment_all_end_and_leave_no_deleted_words(
    reader: Reader, sarvam: FakeSarvam, changed: tuple[str, str], book: str, sql: Any, turn: int
) -> None:
    """Two deletions, a correction or a "Forget", and a run. Each one ends without a deadlock."""
    (one,) = memories(reader)
    third = say(reader, "The lamp is a warning, still.", None, book)
    sarvam.chat = [block("Sees the lamp as a warning.", quote="The lamp is a warning")] * 3
    path = f"/memories/{one['id']}"
    body = {"text": "The lamp is only a lamp.", "idempotency_key": uuid.uuid4().hex}
    start = threading.Barrier(5)

    def do(method: str, path: str, **more: Any) -> int:
        start.wait(10)
        return reader.request(method, path, **more).status_code

    with ThreadPoolExecutor(5) as pool:
        ended = [
            pool.submit(do, "DELETE", f"/events/{changed[turn % 2]}"),
            pool.submit(do, "DELETE", f"/events/{changed[turn % 2]}"),
            pool.submit(do, "DELETE", f"/events/{third}"),
            pool.submit(do, "POST", f"{path}/correction", json=body)
            if turn < 3
            else pool.submit(do, "DELETE", path),
            pool.submit(do, "POST", "/memories/consolidation"),
        ]
        codes = [e.result(40) for e in ended]
    assert set(codes[:2]) <= {204, 404} and 204 in codes[:2], codes
    assert codes[2] == 204 and codes[3] in (200, 204, 404, 409) and codes[4] == 200, codes
    assert sql(
        "select count(*) as n from memories m where exists (select 1 from unnest(m.event_ids) as i"
        " where not exists (select 1 from reader_events e where e.event_id = i))"
        " and m.reader_id = %s",
        reader.id,
    ) == [{"n": 0}]
    assert sql(
        "select count(*) as n from memory_runs where reader_id = %s"
        " and status not in ('done', 'failed')",
        reader.id,
    ) == [{"n": 0}]


def test_a_deletion_waits_for_the_writer(
    reader: Reader, changed: tuple[str, str], database_url: str
) -> None:
    """The lock of the reader comes before each row lock, so the two cannot block each other."""
    with ThreadPoolExecutor(1) as pool, psycopg.connect(database_url) as conn:
        conn.execute(
            "select pg_advisory_xact_lock(hashtextextended('memories:' || %s::text, 0))",
            (reader.id,),
        )
        deletion = pool.submit(reader.request, "DELETE", f"/events/{changed[1]}")
        time.sleep(0.5)
        assert not deletion.done()
        conn.execute("select 1 from memories where reader_id = %s for update", (reader.id,))
        conn.commit()
        assert deletion.result(10).status_code == 204


def test_the_migrations_can_be_undone_and_applied_again(database_url: str) -> None:
    names = (
        "20261229120000_memory_closing.sql",
        "20261229130000_private_words.sql",
        "20261229131000_deletion_rebuild.sql",
        "20261229132000_full_lineage.sql",
        "20261229140000_memory_spans.sql",
        "20261229141000_memory_waiting.sql",
    )

    def run(folder: str, name: str) -> None:
        conn.execute((ROOT / "supabase" / folder / name).read_text(encoding="utf-8"))  # type: ignore[arg-type]

    def schema() -> set[tuple[Any, ...]]:
        rows = conn.execute(SCHEMA).fetchall()  # type: ignore[arg-type]
        return {row for row in rows if "pg.dropped" not in row[1]}  # A column that is gone.

    with psycopg.connect(database_url) as conn, conn.transaction(force_rollback=True):
        conn.execute("create schema if not exists supabase_migrations")
        conn.execute("create table supabase_migrations.schema_migrations (version text)")
        world = make_world(conn, 1)
        before, rows = schema(), world.state()
        for name in reversed(names):
            run("rollback", name)
        without = schema()
        for name in names:
            run("migrations", name)
            if name > names[0]:  # A second run after a failure changes nothing.
                run("migrations", name)
        assert schema() == before != without
        assert not [row for row in without if "forget_words" in str(row) or "closed_by" in str(row)]
        assert world.state() == rows


def test_a_deleted_choice_of_language_brings_the_older_one_back(
    reader: Reader, sarvam: FakeSarvam
) -> None:
    for language in ("hi", "kn"):
        choice = prefer(reader, language, "answer_language")
        catch_up(reader)
    assert texts(reader) == ["Chose answers in Kannada."]
    reader.ok("DELETE", f"/events/{choice}")
    assert texts(reader, None) == ["Chose answers in Hindi."]
