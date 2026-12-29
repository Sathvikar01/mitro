"""What a dream may never do to the memories of a reader.

Each expectation comes from docs/memory-phase-1/contract.md (R1 to R13), not from the code. A mark
`xfail(strict=True)` names a defect of Phase 0 that the code still has. The one who repairs it takes
the mark away. The model is scripted, so these tests say what the code permits, not how often a real
model makes the mistake.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from typing import Any

import httpx
import integrity_lab as lab
import psycopg
import pytest
from conftest import FakeSarvam, Reader
from integrity_lab import LAMP, Claim, scripted_model
from test_memory import (
    PROMISE,
    as_role,
    block,
    book,
    catch_up,
    correct,
    memories,
    prefer,
    read_session,
    reasons,
    remembered,
    say,
    texts,
)

from mitro.config import Settings
from scripts import memory_ops

__all__ = ["book", "remembered"]  # Fixtures.

KEPT = "Sees the lamp as a promise."
THREAT, SEES_THREAT = LAMP["threat"]
QUIET, FINDS_QUIET = "The street is too quiet for me.", "Finds the street too quiet."
WISH = "Please keep your answers short."
CLAIMS = {words: Claim("lamp", memory) for words, memory in LAMP.values()} | {
    QUIET: Claim("street", FINDS_QUIET)
}


def defect(name: str) -> pytest.MarkDecorator:
    return pytest.mark.xfail(strict=True, reason=name)


def update(memory: str, quote: str, target: str = "M1", kind: str = "semantic") -> str:
    return block(memory, action=f"UPDATE {target}", kind=kind, quote=quote)


def dream(reader: Reader, sarvam: FakeSarvam, model: Callable[[str], str], times: int = 1) -> None:
    """Let the reader come back some times. Nothing waits after it that this code would read."""
    for _ in range(times):
        sarvam.chat = [model] * 8
        catch_up(reader)
    sarvam.chat = []


def fate(sql: Any, event: str) -> str:
    """Where the words of one statement went. "lost": read, and no memory names them."""
    (row,) = sql(
        "select exists (select 1 from memories where event_ids @> array[e.id])"
        " or exists (select 1 from memory_support where event_id = e.id) as cited,"
        " exists (select 1 from memory_checkpoints where event_id = e.id) as read"
        " from (select %s::uuid as id) e",
        event,
    )
    return "memory" if row["cited"] else "lost" if row["read"] else "waiting"


def evidence(reader: Reader, text: str) -> list[str]:
    (page,) = [m for m in memories(reader) if m["text"] == text]
    return [e["words"] for e in page["evidence"]]


# F1 to F3: words about something else (R1, R2) -------------------------------------------------


@pytest.mark.parametrize("corrected", [False, True], ids=["formed", "corrected"])
@defect("F1")
def test_words_about_something_else_close_no_memory(
    reader: Reader, sarvam: FakeSarvam, book: str, remembered: dict[str, Any], corrected: bool
) -> None:
    before = KEPT
    if corrected:
        before = "I see the lamp as grief."
        assert correct(reader, remembered["id"], before).is_success
    sarvam.chat = [update(FINDS_QUIET, "The street is too quiet")]
    read_session(reader, book, QUIET)
    assert sorted(texts(reader)) == sorted([before, FINDS_QUIET])


@pytest.fixture
def everywhere(reader: Reader, sarvam: FakeSarvam) -> str:
    """A thought that belongs to no book."""
    say(reader, PROMISE)
    dream(reader, sarvam, scripted_model(CLAIMS))
    assert texts(reader) == [KEPT]
    return KEPT


@pytest.mark.parametrize("typed", [False, True], ids=["said", "typed"])
@defect("F2")
def test_a_wish_closes_no_memory_of_another_kind(
    reader: Reader, sarvam: FakeSarvam, everywhere: str, typed: bool
) -> None:
    prefer(reader, WISH) if typed else say(reader, WISH)
    sarvam.chat = [
        update("Wants short answers.", "Please keep your answers short", kind="preference")
    ]
    catch_up(reader)
    assert everywhere in texts(reader)
    if typed:  # What the reader typed as a wish is always kept.
        assert WISH in texts(reader)


@pytest.fixture
def wished(reader: Reader, sarvam: FakeSarvam) -> str:
    prefer(reader, WISH)
    sarvam.chat = ["NONE"]
    catch_up(reader)
    assert texts(reader) == [WISH]
    return WISH


@defect("F2")
def test_a_thought_closes_no_wish(
    reader: Reader, sarvam: FakeSarvam, book: str, wished: str
) -> None:
    sarvam.chat = [update(FINDS_QUIET, "The street is too quiet")]
    read_session(reader, book, QUIET)
    assert wished in texts(reader)


@defect("F3")
def test_a_wish_is_not_taken_back_with_words_about_something_else(
    reader: Reader, sarvam: FakeSarvam, book: str, wished: str
) -> None:
    sarvam.chat = ["ACTION: RETRACT M1\nQUOTE E1: The street is too quiet\nEND"]
    read_session(reader, book, QUIET)
    assert texts(reader) == [wished]


# F4 and F5: the time of the words, not of the run (R3, R4) -------------------------------------


@defect("F4/V4")
def test_older_words_of_an_open_session_do_not_replace_a_newer_view(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    session = reader.open(book)
    say(reader, THREAT, session, book)
    say(reader, PROMISE, None, book)
    dream(reader, sarvam, scripted_model(CLAIMS))
    assert texts(reader) == [KEPT]
    sarvam.chat = [update(SEES_THREAT, "The lamp is a threat")]
    reader.ok("POST", f"/sessions/{session}/end")
    assert texts(reader) == [KEPT]
    assert reasons(sql, reader) == ["older_statement"]


@defect("F5/V3")
def test_a_view_that_returns_in_one_long_session_is_the_view_in_use(
    reader: Reader, sarvam: FakeSarvam, book: str, remembered: dict[str, Any]
) -> None:
    """The statement 25 is in the second batch. It is older than the run that read the first."""
    sarvam.chat = [scripted_model(CLAIMS)] * 4
    read_session(reader, book, THREAT, *(f"Quiet page number {n}." for n in range(23)), PROMISE)
    assert texts(reader) == [KEPT]


def test_a_view_that_returns_in_a_later_session_is_the_view_in_use(
    reader: Reader, sarvam: FakeSarvam, book: str, remembered: dict[str, Any]
) -> None:
    for words, view in ((THREAT, SEES_THREAT), (PROMISE, KEPT), (THREAT, SEES_THREAT)):
        sarvam.chat = [scripted_model(CLAIMS)]
        read_session(reader, book, words)
        assert texts(reader) == [view]


@pytest.mark.parametrize("part", range(5))
@defect("F4/F5")
def test_the_order_of_reading_does_not_change_the_result(
    new_reader: Callable[[], Reader], sarvam: FakeSarvam, shared_book: str, sql: Any, part: int
) -> None:
    """30 histories, 4 orders of each, with an open session and statements outside of it."""
    chosen = [lab.arrival(n, order) for n in range(part, 30, 5) for order in range(4)]
    wrong = []
    for history in chosen:
        reader, model = new_reader(), scripted_model(history.claims)

        def ready(model: Callable[[str], str] = model) -> None:
            sarvam.chat = [model] * 8

        row = lab.score(sql, reader.id, history, lab.play(reader, history, shared_book, ready))
        good = sorted(texts(reader)) == history.final_texts
        assert good == bool(row["state_right"])  # By ids it sees the same as the texts say.
        if not good:
            wrong.append((history.id, row["shown"]))
    assert wrong == []


@pytest.mark.parametrize("part", range(3))
@defect("F4/F5")
def test_any_order_of_arrival_gives_the_state_in_time_order(
    new_reader: Callable[[], Reader], sarvam: FakeSarvam, sql: Any, part: int
) -> None:
    """Harder than the app allows today: each statement can come at any place, one at a time."""
    wrong = []
    for number in range(part, 30, 3):
        views = lab.sampled_views(number)
        steps = [lab.said(f"s{i}", topic, view) for i, (topic, view) in enumerate(views)]
        history = lab.History(f"any-{number}", tuple(steps))
        reader, keys = new_reader(), {}
        for i in lab.random.Random(f"any-{number}").sample(range(len(steps)), len(steps)):
            (row,) = sql(
                "insert into reader_events (reader_id, event_type, author, payload,"
                " idempotency_key, created_at) values (%s, 'REFLECTION_RECORDED', 'reader',"
                " %s::jsonb, %s, now() - interval '1 day' + make_interval(mins => %s))"
                " returning event_id::text",
                reader.id, json.dumps({"text": steps[i].text}), uuid.uuid4().hex, i,
            )  # fmt: skip
            keys[steps[i].key] = row["event_id"]
            dream(reader, sarvam, scripted_model(history.claims))
        found = lab.score(sql, reader.id, history, {"keys": keys, "outcomes": []})
        good = sorted(texts(reader)) == history.final_texts
        assert good == bool(found["state_right"])  # By ids it sees the same as the texts say.
        if not good:
            wrong.append((history.id, found["shown"]))
    assert wrong == []


# What the reader really says still works -------------------------------------------------------


@pytest.mark.parametrize("corrected", [False, True], ids=["formed", "corrected"])
def test_a_true_change_of_mind_replaces_the_memory(
    reader: Reader, sarvam: FakeSarvam, book: str, remembered: dict[str, Any], corrected: bool
) -> None:
    if corrected:
        assert correct(reader, remembered["id"], "I see the lamp as grief.").is_success
    sarvam.chat = [update(SEES_THREAT, "The lamp is a threat")]
    read_session(reader, book, "I was wrong about the lamp. The lamp is a threat to me.")
    assert texts(reader) == [SEES_THREAT]


def test_a_true_retraction_ends_a_thought_and_a_wish(
    reader: Reader, sarvam: FakeSarvam, book: str, wished: str
) -> None:
    sarvam.chat = [scripted_model(CLAIMS)]
    read_session(reader, book, PROMISE)
    taken = {KEPT: "Forget what I said about the lamp.", WISH: "Forget my wish for short answers."}
    for memory, words in taken.items():
        ref = {m["text"]: f"M{i}" for i, m in enumerate(memories(reader), start=1)}[memory]
        sarvam.chat = [f"ACTION: RETRACT {ref}\nQUOTE E1: {words}\nEND"]
        read_session(reader, book, words)
        assert memory not in texts(reader)
    assert sorted(texts(reader, "retracted")) == sorted(taken)


def test_a_wish_replaces_a_wish(reader: Reader, sarvam: FakeSarvam, wished: str) -> None:
    longer = "Please make your answers longer."
    prefer(reader, longer)
    sarvam.chat = [update("x", "Please make your answers longer", kind="preference")]
    catch_up(reader)
    assert (texts(reader), texts(reader, "superseded")) == ([longer], [wished])


def test_a_real_repeat_is_one_more_source(
    reader: Reader, sarvam: FakeSarvam, book: str, remembered: dict[str, Any]
) -> None:
    sarvam.chat = [scripted_model(CLAIMS)]
    read_session(reader, book, PROMISE)
    (one,) = memories(reader, None)
    assert (one["id"], len(one["evidence"])) == (remembered["id"], 2)


# F11 and F12 ------------------------------------------------------------------------------------


@defect("F11")
def test_a_change_to_a_view_that_is_in_use_closes_the_old_view(
    reader: Reader, sarvam: FakeSarvam, book: str, remembered: dict[str, Any]
) -> None:
    sarvam.chat = [block(SEES_THREAT, quote="The lamp is a threat")]
    read_session(reader, book, THREAT)
    assert sorted(texts(reader)) == [KEPT, SEES_THREAT]
    now = "The lamp is a threat, and no promise at all."
    ref = {m["text"]: f"M{i}" for i, m in enumerate(memories(reader), start=1)}[KEPT]
    sarvam.chat = [update(SEES_THREAT, "The lamp is a threat", ref)]
    read_session(reader, book, now)
    assert texts(reader) == [SEES_THREAT]
    assert now in evidence(reader, SEES_THREAT)


@defect("F12")
def test_words_in_one_book_do_not_narrow_a_memory_for_every_book(
    reader: Reader, sarvam: FakeSarvam, book: str, everywhere: str
) -> None:
    sarvam.chat = [update(SEES_THREAT, "The lamp is a threat")]
    read_session(reader, book, THREAT)
    assert SEES_THREAT in texts(reader)
    # Replaced or not: a thought about the lamp is still there for every other book.
    assert any(m["book_id"] is None and "lamp" in m["text"] for m in memories(reader))


# F18: the last text of a note -------------------------------------------------------------------


@defect("F18")
def test_only_the_last_text_of_an_edited_note_is_read(
    reader: Reader, sarvam: FakeSarvam, book: str
) -> None:
    session, passage = reader.open(book), reader.passages(book)[0]
    mark = {"id": str(uuid.uuid4()), "passage_id": passage["id"], "session_id": session}
    mark |= {"start_offset": 0, "end_offset": 5, "note": QUIET}
    reader.ok("POST", f"/books/{book}/highlights", json=mark)
    body = {"note": THREAT, "session_id": session}
    reader.ok("PATCH", f"/highlights/{mark['id']}", json=body)
    sarvam.chat = [scripted_model(CLAIMS)]
    reader.ok("POST", f"/sessions/{session}/end")
    assert texts(reader, None) == [SEES_THREAT]
    assert QUIET not in sarvam.prompts[-1]


# Silent loss: a memory exists, or the event still waits ----------------------------------------

IDEAS = {f"The {word} worries me a lot.": f"Finds the {word} worrying." for word in lab.MANY}


@defect("F8/V5")
def test_twelve_ideas_in_one_batch_are_not_lost(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    model = scripted_model({w: Claim(w, m) for w, m in IDEAS.items()})
    sarvam.chat = [model] * 8
    events = read_session(reader, book, *IDEAS)
    assert "lost" not in [fate(sql, event) for event in events]
    dream(reader, sarvam, model, times=3)
    assert "lost" not in [fate(sql, event) for event in events]


@defect("finish_reason length")
def test_a_cut_reply_loses_no_statement(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    """The reply ends in the second of three ideas, and the service says so."""
    said = dict(list(IDEAS.items())[:3])
    model = scripted_model({w: Claim(w, m) for w, m in said.items()})
    whole = model("\n".join(f'<event id="E{i}" t>{w}</event>' for i, w in enumerate(said, 1)))
    cut = whole[: whole.index("KIND", whole.index("ACTION", 10))]
    choice = {"message": {"content": cut}, "finish_reason": "length"}
    usage = {"prompt_tokens": 1000, "completion_tokens": 1200}
    sarvam.chat = [httpx.Response(200, json={"choices": [choice], "usage": usage}), *[model] * 7]
    events = read_session(reader, book, *said)
    assert "lost" not in [fate(sql, event) for event in events]
    dream(reader, sarvam, model, times=2)
    assert "lost" not in [fate(sql, event) for event in events]


@pytest.mark.parametrize(
    "change",
    [
        "update memories set status = 'retracted', updated_at = clock_timestamp(),"
        " closed_by = 'reader' where reader_id = %s",
        "delete from memories where reader_id = %s",
    ],
    ids=["stopped", "deleted"],
)
@defect("stale target")
def test_a_target_that_changes_during_the_run_loses_no_statement(
    reader: Reader,
    sarvam: FakeSarvam,
    book: str,
    remembered: dict[str, Any],
    sql: Any,
    change: str,
) -> None:
    def meanwhile(_: str) -> str:
        sql(change, reader.id)
        return update(SEES_THREAT, "The lamp is a threat")

    sarvam.chat = [meanwhile, *[scripted_model(CLAIMS)] * 7]
    (event,) = read_session(reader, book, THREAT)
    assert fate(sql, event) != "lost"
    dream(reader, sarvam, scripted_model(CLAIMS), times=2)
    assert fate(sql, event) != "lost"
    assert KEPT not in texts(reader)  # The reader closed it, and nothing brings it back (R12).


@defect("evidence cap")
def test_a_change_of_a_memory_with_40_sources_cuts_none_off(
    reader: Reader, sarvam: FakeSarvam, book: str, sql: Any
) -> None:
    events = [say(reader, f"{PROMISE} Evening {n}.", None, book) for n in range(40)]
    dream(reader, sarvam, lambda _: "NONE")
    sql(
        "insert into memories (reader_id, kind, text, event_ids, book_id)"
        " values (%s, 'semantic', %s, %s::uuid[], %s)",
        reader.id, KEPT, events, book,
    )  # fmt: skip
    sarvam.chat = [update(SEES_THREAT, "The lamp is a threat")]
    (new,) = read_session(reader, book, THREAT)
    (used,) = sql(
        "select m.text, array(select unnest(m.event_ids) union select s.event_id from"
        " memory_support s where s.memory_id = m.id)::text[] as sources"
        " from memories m where m.reader_id = %s and m.status = 'active'",
        reader.id,
    )
    if used["text"] == KEPT:  # Refused, and with a reason.
        assert set(used["sources"]) == set(events)
        assert "too_much_evidence" in reasons(sql, reader)
    else:
        assert set(used["sources"]) == {*events, new}


# F9 and F10: deletion (R10 to R12) --------------------------------------------------------------


@pytest.fixture
def changed(reader: Reader, sarvam: FakeSarvam, book: str) -> dict[str, str]:
    """The reader saw a promise, and then a threat. The event of each."""
    events = {}
    for words in (PROMISE, THREAT):
        sarvam.chat = [scripted_model(CLAIMS)]
        (events[words],) = read_session(reader, book, words)
    assert (texts(reader), texts(reader, "superseded")) == ([SEES_THREAT], [KEPT])
    return events


@pytest.mark.parametrize(
    ("gone", "left"), [(PROMISE, (THREAT, SEES_THREAT)), (THREAT, (PROMISE, KEPT))],
    ids=["oldest", "newest"],
)  # fmt: skip
@defect("F9/F10/V6")
def test_after_a_deletion_the_other_words_still_count(
    reader: Reader,
    sarvam: FakeSarvam,
    changed: dict[str, str],
    gone: str,
    left: tuple[str, str],
) -> None:
    reader.ok("DELETE", f"/events/{changed[gone]}")
    dream(reader, sarvam, scripted_model(CLAIMS))
    assert texts(reader) == [left[1]]
    assert evidence(reader, left[1]) == [left[0]]


@pytest.mark.parametrize(
    "gone",
    [
        pytest.param(PROMISE, id="oldest"),
        # The older version stays closed, and still names the deleted event as the reason.
        pytest.param(THREAT, id="newest", marks=defect("F10")),
    ],
)
def test_nothing_made_from_deleted_words_is_left(
    reader: Reader, sarvam: FakeSarvam, changed: dict[str, str], sql: Any, gone: str
) -> None:
    event = changed[gone]
    reader.ok("DELETE", f"/events/{event}")
    dream(reader, sarvam, scripted_model(CLAIMS))
    assert {PROMISE: KEPT, THREAT: SEES_THREAT}[gone] not in texts(reader, None)
    for table, column in (
        ("reader_events", "event_id"), ("memory_support", "event_id"),
        ("memory_checkpoints", "event_id"),
    ):  # fmt: skip
        assert sql(f"select 1 from {table} where {column} = %s", event) == [], table
    assert (
        sql(
            "select text, status, closed_event_ids from memories where reader_id = %s"
            " and coalesce(event_ids || closed_event_ids, event_ids) @> array[%s::uuid]",
            reader.id, event,
        )
        == []
    )  # fmt: skip


@pytest.mark.parametrize("how", ["forgotten", "stopped"])
def test_a_deletion_brings_back_nothing_that_the_reader_closed(
    reader: Reader, sarvam: FakeSarvam, changed: dict[str, str], how: str
) -> None:
    (page,) = memories(reader)
    path = f"/memories/{page['id']}"
    if how == "forgotten":
        reader.ok("DELETE", path)
    else:
        reader.ok("POST", f"{path}/retraction")
    reader.ok("DELETE", f"/events/{changed[PROMISE]}")
    dream(reader, sarvam, scripted_model(CLAIMS))
    assert texts(reader) == []


@defect("F10 corrected")
def test_a_correction_is_in_use_again_when_the_words_that_closed_it_go(
    reader: Reader, sarvam: FakeSarvam, book: str, remembered: dict[str, Any]
) -> None:
    """The older sentence that the reader corrected stays closed."""
    grief = "I see the lamp as grief."
    assert correct(reader, remembered["id"], grief).is_success
    sarvam.chat = [scripted_model(CLAIMS, {grief: "lamp"})]
    (event,) = read_session(reader, book, THREAT)
    assert texts(reader) == [SEES_THREAT]
    reader.ok("DELETE", f"/events/{event}")
    dream(reader, sarvam, scripted_model(CLAIMS, {grief: "lamp"}))
    assert texts(reader) == [grief]


# S3/V7: a private event is never behind a memory (R9) ------------------------------------------

WAYS = {
    "evidence": "insert into memories (reader_id, kind, text, event_ids, book_id)"
    " values (%(reader)s, 'semantic', 'A thought.', array[%(event)s::uuid], %(book)s)",
    "support": "insert into memory_support (memory_id, event_id, reader_id)"
    " values (%(memory)s, %(event)s, %(reader)s)",
    "closing": "update memories set status = 'superseded', updated_at = clock_timestamp(),"
    " closed_by = 'run', closed_said_at = now(), closed_event_ids = array[%(event)s::uuid]"
    " where id = %(memory)s",
    "checkpoint": "insert into memory_checkpoints (event_id, reader_id, memory_ids)"
    " values (%(event)s, %(reader)s, array[%(memory)s::uuid])",
}


@pytest.mark.parametrize("role", ["postgres", "memory_writer"])
@pytest.mark.parametrize("way", WAYS)
@defect("S3/V7")
def test_the_database_refuses_a_private_event_behind_a_memory(
    reader: Reader,
    book: str,
    remembered: dict[str, Any],
    database_url: str,
    role: str,
    way: str,
) -> None:
    private = str(uuid.uuid4())
    body = {"session_id": private, "without_memory": True}
    reader.ok("POST", f"/books/{book}/sessions", json=body)
    secret, open_ = say(reader, THREAT, private, book), say(reader, THREAT, None, book)
    values = {"reader": reader.id, "book": book, "memory": remembered["id"]}
    with psycopg.connect(database_url) as conn:
        # The same statement with an ordinary event is fine, so only the mark is refused.
        with conn.transaction(force_rollback=True):
            if role != "postgres":
                as_role(conn, role, reader.id)
            assert conn.execute(WAYS[way], values | {"event": open_}).rowcount == 1
        with pytest.raises(psycopg.Error), conn.transaction(force_rollback=True):
            if role != "postgres":
                as_role(conn, role, reader.id)
            conn.execute(WAYS[way], values | {"event": secret})
            conn.execute("set constraints all immediate")


# Retry and ownership ----------------------------------------------------------------------------


@pytest.mark.parametrize("stage", ["draft", "check"])
def test_a_retry_after_a_failure_writes_once(
    reader: Reader,
    sarvam: FakeSarvam,
    book: str,
    remembered: dict[str, Any],
    sql: Any,
    stage: str,
) -> None:
    down = httpx.Response(400, json={})
    model = scripted_model(CLAIMS)
    sarvam.chat, sarvam.meaning = ([down], None) if stage == "draft" else ([model], down)
    (event,) = read_session(reader, book, THREAT)
    assert (texts(reader), fate(sql, event)) == ([KEPT], "waiting")
    sarvam.meaning = None
    dream(reader, sarvam, model, times=2)
    assert (texts(reader), texts(reader, "superseded")) == ([SEES_THREAT], [KEPT])
    count = "select count(*)::int as n from {} where reader_id = %s"
    assert [
        sql(count.format(table), reader.id)[0]["n"]
        for table in ("memories", "memory_checkpoints", "memory_proposals")
    ] == [2, 2, 2]


def test_another_reader_is_never_touched(
    reader: Reader, new_reader: Callable[[], Reader], sarvam: FakeSarvam, shared_book: str, sql: Any
) -> None:
    """Both read the same book and say the same words."""
    other, model = new_reader(), scripted_model(CLAIMS)
    for person in (other, reader):
        for words in (PROMISE, QUIET, THREAT):
            sarvam.chat = [model]
            read_session(person, shared_book, words)

    def all_of_the_other() -> list[Any]:
        tables = "memories memory_support memory_checkpoints memory_runs memory_proposals".split()
        return [
            sql(
                f"select to_jsonb(t) as row from {table} t where reader_id = %s order by 1",
                other.id,
            )
            for table in (*tables, "reader_events")
        ]

    before = all_of_the_other()
    assert len(before[0]) == 3
    events = sql(
        "select event_id::text as id from reader_events where reader_id = %s"
        " and event_type = 'REFLECTION_RECORDED' order by created_at",
        reader.id,
    )
    page = {m["text"]: m["id"] for m in memories(reader)}
    assert correct(reader, page[FINDS_QUIET], "The street is calm.").is_success
    reader.ok("DELETE", f"/events/{events[0]['id']}")
    dream(reader, sarvam, model)
    for memory in memories(reader):
        reader.ok("DELETE", f"/memories/{memory['id']}")
    reader.ok("DELETE", "/history")
    assert all_of_the_other() == before


# The instruments --------------------------------------------------------------------------------


def report(mode: Any, **changes: Any) -> lab.Report:
    data = lab.manifest(mode, Settings(_env_file=None), []) | changes
    return lab.Report(mode, data)


def test_scripted_and_live_results_never_stand_for_each_other() -> None:
    scripted, live = report("scripted"), report("live")
    assert "mode: scripted" in lab.render(scripted, "scripted")
    with pytest.raises(lab.MixedModes):
        lab.merge([scripted, live])
    for one, other in ((scripted, "live"), (live, "scripted")):
        with pytest.raises(lab.MixedModes):
            lab.render(one, other)
    relabelled = scripted.as_dict() | {"mode": "live"}
    with pytest.raises(lab.MixedModes):
        lab.Report.load(relabelled)
    with pytest.raises(lab.MixedModes):
        lab.Report.load({k: v for k, v in relabelled.items() if k != "mode"})
    scripted.mode = "live"  # Also not after it was made.
    with pytest.raises(lab.MixedModes):
        lab.render(scripted)
    with pytest.raises(ValueError, match="model"):
        lab.merge([live, report("live", model="another")])


@pytest.mark.parametrize(
    "words",
    [
        "run --out x.json --live",
        "run --out x.json --live --max-inr 0",
        "run --out x.json --max-inr 5",
        "run --out x.json --live --max-inr 5 --confused",
        "run",
        "relations --out x.json --live",
        "relations --live --max-inr 5",
    ],
)
def test_a_paid_run_needs_both_its_switch_and_its_limit(
    words: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("run", "relations"):
        monkeypatch.setattr(memory_ops, name, lambda _: pytest.fail("It started."))
    with pytest.raises(SystemExit) as stopped:
        memory_ops.main(words.split())
    assert stopped.value.code == 2


@pytest.mark.parametrize("limit", [0.05, 0.75])
def test_a_live_run_stops_at_its_limit(
    new_reader: Callable[[], Reader], sarvam: FakeSarvam, shared_book: str, sql: Any, limit: float
) -> None:
    """With the fake service. The first limit is below one dream, the second below two histories."""
    sql("delete from model_calls")
    chosen = [h for h in lab.fixed_histories() if h.id in ("form-two", "take-back")] * 9
    sarvam.chat = ["NONE"] * 99
    settings = Settings(_env_file=None)
    found = memory_ops.run_live(new_reader, sql, shared_book, chosen, settings, limit)
    assert found.stopped == f"max_inr {limit}"
    assert (found.mode, len(found.rows) < len(chosen)) == ("live", True)
    assert found.cost_inr <= limit
    assert (len(found.rows) == 0) == (limit == 0.05)


def test_the_score_counts_a_false_closing_and_a_lost_statement(
    new_reader: Callable[[], Reader], sarvam: FakeSarvam, shared_book: str, sql: Any
) -> None:
    """A result that is made by hand, so that the score does not depend on the state of the code."""
    reader = new_reader()
    steps = (lab.said("a", "lamp", "promise"), lab.said("p", "parrot", "wise"))
    lost = lab.Step("say", "l", THREAT, "debt", "x", "Sees a debt.")
    history = lab.History("by-hand", (*steps, lost))
    keys = {s.key: say(reader, s.text) for s in history.steps}
    (old,) = sql(
        "insert into memories (reader_id, kind, text, event_ids) values"
        " (%s, 'semantic', %s, array[%s::uuid]) returning id",
        reader.id, KEPT, keys["a"],
    )  # fmt: skip
    sql(
        "update memories set status = 'superseded', closed_by = 'run', closed_said_at = now(),"
        " closed_event_ids = array[%s::uuid] where id = %s",
        keys["p"], old["id"],
    )  # fmt: skip
    sql(
        "insert into memories (reader_id, kind, text, event_ids, supersedes_id) values"
        " (%s, 'semantic', 'Finds the parrot wise.', array[%s, %s]::uuid[], %s)",
        reader.id, keys["p"], keys["a"], old["id"],
    )  # fmt: skip
    sql(
        "insert into memory_checkpoints (event_id, reader_id)"
        " select event_id, reader_id from reader_events where reader_id = %s"
        " and event_type = 'REFLECTION_RECORDED'",
        reader.id,
    )
    row = lab.score(sql, reader.id, history, {"keys": keys, "outcomes": []})
    assert (row["run_closings"], row["false_closures"]) == (1, 1)
    assert (row["expected"], row["found"], row["active"], row["right"]) == (3, 1, 1, 1)
    assert (row["silent_loss"], row["bad_evidence"], row["evidence"]) == (1, 0, 3)
    metrics = lab.summary([row])
    assert metrics["false_closures"] == {"n": 1, "of": 1, "rate": 1.0}
    assert metrics["reconstruction"]["rate"] is None  # Nothing was deleted. That is not a zero.


def test_the_relation_set_is_whole() -> None:
    rows = memory_ops.load_relations()
    assert memory_ops.check_relations(rows) == []
    count = {v: sum(row["verdict"] == v for row in rows) for v in memory_ops.VERDICTS}
    assert min(count["REPLACES"], count["UNRELATED"]) >= 150
    right = memory_ops.relation_scores(rows, [row["verdict"] for row in rows])
    assert (right["false_closings"]["n"], right["lost_changes"]["n"]) == (0, 0)
    always = memory_ops.relation_scores(rows, ["REPLACES"] * len(rows))
    assert (always["false_closings"]["rate"], always["lost_changes"]["rate"]) == (1.0, 0.0)
    never = memory_ops.relation_scores(rows, [None] * len(rows))
    assert (never["false_closings"]["rate"], never["lost_changes"]["rate"]) == (0.0, 1.0)


def test_the_query_for_the_owner_reads_only_and_finds_a_wrong_closing(
    reader: Reader, sarvam: FakeSarvam, database_url: str, sql: Any
) -> None:
    query = memory_ops.CLOSINGS_SQL
    assert query.split("\n")[1] == "begin transaction read only;"
    body = query.split(";", 1)[1].rsplit("rollback;", 1)[0]

    def counts() -> dict[str, int]:
        with psycopg.connect(database_url) as conn:
            conn.read_only = True
            return {name[0]: n for name, n in conn.execute(body).fetchall()}

    before = counts()
    say(reader, PROMISE)
    dream(reader, sarvam, scripted_model(CLAIMS))
    (event,) = (e["event_id"] for e in memories(reader)[0]["evidence"])
    wish = prefer(reader, WISH)
    (old,) = sql(
        "update memories set status = 'superseded' where reader_id = %s returning id", reader.id
    )
    sql(
        "insert into memories (reader_id, kind, text, event_ids, supersedes_id) values"
        " (%s, 'preference', %s, array[%s, %s]::uuid[], %s)",
        reader.id, WISH, wish, event, old["id"],
    )  # fmt: skip
    after = counts()
    changed = {name: after[name] - before[name] for name in after if after[name] != before[name]}
    assert changed == {"0": 1, "1": 1, "3": 1}
