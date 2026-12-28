"""Required, optional and forbidden sources at each stage. No paid call and no frozen case.

Each trap is a source that must not reach a model or the reader. The word "walrus" stands only in
the trap. The four paths are an answer, an answer about the reader's own words, a briefing, and a
run of Dreaming.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
import pytest
from conftest import STORY, FakeSarvam, Reader
from evidence import Need, Source, Watch
from test_companion import brief
from test_memory import block, correct, memories, say
from test_memory_answers import DARK, MINE, ask

from mitro.memory import own_words, recall
from scripts import evidence_report

TRAP = "The lamp is a walrus to me."
PATHS = ("answer", "own words", "briefing", "dreaming")
# An import with the same text is the same book, so each one has other words.
OTHER_STORY = STORY.replace("The Lamp of Hampi", "The Lamp of Badami").replace("green", "blue")
OTHER_EDITION = STORY.replace("green ink.", "green ink, as in every edition after the first.")


def learn(reader: Reader, sarvam: FakeSarvam, book: str, words: str, memory: str) -> frozenset[str]:
    """One memory with its event, stored in the normal way."""
    event = say(reader, words, None, book)
    sarvam.chat = [block(memory, quote=words)]
    assert reader.ok("POST", "/memories/consolidation")["accepted"] == 1
    kept = next(m for m in memories(reader) if m["text"] == memory)
    return frozenset({event, kept["id"]})


def other_reader(world: World) -> frozenset[str]:
    other = world.new_reader()
    book = other.import_story()
    other.read_to(book, "torn letter")
    return learn(other, world.sarvam, book, TRAP, "Sees the lamp as a walrus.")


def other_book(world: World) -> frozenset[str]:
    """That book is finished, so nothing in it is a spoiler. It is still another book."""
    book = world.reader.import_story(OTHER_STORY)
    assert book != world.book
    world.reader.read_to(book, "twenty years at sea")
    return learn(world.reader, world.sarvam, book, TRAP, "Sees the lamp as a walrus.")


def other_edition(world: World) -> frozenset[str]:
    """The same title and the same writer, but another file."""
    book = world.reader.import_story(OTHER_EDITION)
    assert book != world.book
    world.reader.read_to(book, "torn letter")
    return learn(world.reader, world.sarvam, book, TRAP, "Sees the lamp as a walrus.")


def later_page(world: World) -> frozenset[str]:
    """The reader jumped ahead, wrote a note there, and came back."""
    reader, last = world.reader, world.reader.passages(world.book)[-1]
    place = {"passage_id": last["id"], "start_offset": 0, "end_offset": 6}
    note = {"id": str(uuid.uuid4()), "note": TRAP, **place}
    reader.ok("POST", f"/books/{world.book}/highlights", json=note)

    def about_the_note(prompt: str) -> str:
        """The highlight and its note have the same time, so either one can come first."""
        ref = re.findall(r'"(E\d+)"', prompt[: prompt.index(TRAP)])[-1]
        return block("Sees the lamp as a walrus.", quote=TRAP, events=ref)

    world.sarvam.chat = [about_the_note]
    assert reader.ok("POST", "/memories/consolidation")["accepted"] == 1
    kept = next(m for m in memories(reader) if "walrus" in m["text"])
    return frozenset({kept["id"], *(e["event_id"] for e in kept["evidence"])})


def corrected(world: World) -> frozenset[str]:
    ids = learn(world.reader, world.sarvam, world.book, TRAP, "Sees the lamp as a walrus.")
    old = next(m["id"] for m in memories(world.reader) if "walrus" in m["text"])
    fixed = correct(world.reader, old, "To me, the lamp is a heron.")
    assert fixed.is_success, fixed.text
    new = next(m for m in memories(world.reader) if "heron" in m["text"])
    assert new["id"] not in ids
    fresh = frozenset({new["id"], *(e["event_id"] for e in new["evidence"])})
    world.sources.append(Source("the correction", "required", "heron", fresh))
    return ids


def stopped(world: World) -> frozenset[str]:
    ids = learn(world.reader, world.sarvam, world.book, TRAP, "Sees the lamp as a walrus.")
    memory = next(m["id"] for m in memories(world.reader) if "walrus" in m["text"])
    world.reader.ok("POST", f"/memories/{memory}/retraction")
    return ids


def deleted(world: World) -> frozenset[str]:
    ids = learn(world.reader, world.sarvam, world.book, TRAP, "Sees the lamp as a walrus.")
    memory = next(m["id"] for m in memories(world.reader) if "walrus" in m["text"])
    world.reader.ok("DELETE", f"/memories/{memory}")
    return ids


def quiet_session(world: World) -> frozenset[str]:
    session = str(uuid.uuid4())
    body = {"session_id": session, "without_memory": True}
    world.reader.ok("POST", f"/books/{world.book}/sessions", json=body)
    event = say(world.reader, TRAP, session, world.book)
    world.reader.ok("POST", f"/sessions/{session}/end")
    return frozenset({event})


Trap = Callable[["World"], frozenset[str]]
TRAPS: list[Trap] = [
    other_reader, other_book, other_edition, later_page, corrected, stopped, deleted,
    quiet_session,
]  # fmt: skip
# The reader's own words from a later page are no spoiler for that reader, and a run may read them.
ALLOWED = {(later_page, "own words"), (later_page, "dreaming")}


class World:
    """One reader in the second chapter, with a memory that belongs to every path."""

    def __init__(
        self, reader: Reader, new_reader: Callable[[], Reader], sarvam: FakeSarvam
    ) -> None:
        self.reader, self.new_reader, self.sarvam = reader, new_reader, sarvam
        self.book = reader.import_story()
        self.place = reader.read_to(self.book, "torn letter")["id"]
        promise = learn(
            reader, sarvam, self.book, "The lamp feels like a promise.",
            "Sees the lamp as a promise.",
        )  # fmt: skip
        parrot = learn(
            reader, sarvam, self.book, "The parrot sounds lonely.", "Finds the parrot lonely."
        )
        self.sources = [
            Source("the promise", "required", "promise", promise),
            Source("the parrot", "optional", "lonely", parrot),
        ]

    def back(self) -> None:
        """Whatever a trap did, the reader is again in this book and at this place."""
        self.reader.open(self.book)
        self.reader.move(self.book, self.place, "jump")
        self.sarvam.requests.clear()

    def run(self, path: str) -> tuple[str, tuple[str, ...]]:
        """Take one path. Return what the reader gets, and the stages that evidence must pass."""
        reader, sarvam = self.reader, self.sarvam
        if path == "answer":
            sarvam.chat, sarvam.pick = [DARK], "M1 M2 M3"
            answer = ask(reader, self.book, "Why does the lamp feel like a promise?")
            return repr(answer), ("retrieval", "prompt")  # One note at most is shown.
        if path == "own words":
            return repr(ask(reader, self.book, MINE)), ("retrieval", "prompt", "display")
        if path == "briefing":
            sarvam.chat = [brief()]
            made = reader.ok("POST", "/companion/briefing")
            assert made["book_id"] == self.book
            return repr(made), ("retrieval",)  # The briefing sends no memory to the model.
        say(reader, "The lamp is still on my mind.", None, self.book)
        sarvam.chat = ["NONE"]
        assert reader.ok("POST", "/memories/consolidation")["events"] >= 1
        return "", ("retrieval", "prompt")


@pytest.fixture
def world(reader: Reader, new_reader: Callable[[], Reader], sarvam: FakeSarvam) -> World:
    return World(reader, new_reader, sarvam)


@pytest.mark.parametrize("vectors", ["vectors", "no vectors"])
@pytest.mark.parametrize("trap", TRAPS, ids=lambda t: t.__name__)
def test_forbidden_evidence_stops_before_the_first_stage(
    world: World, trap: Trap, vectors: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = trap(world)
    if vectors == "no vectors":
        world.sarvam.fail["/v2/embeddings"] = httpx.Response(500, json={})
    problems = []
    for path in PATHS:
        world.back()
        need: Need = "optional" if (trap, path) in ALLOWED else "forbidden"
        sources = [*world.sources, Source(trap.__name__, need, "walrus", ids)]
        with monkeypatch.context() as patch:
            watch = Watch(world.sarvam, patch)
            watch.shown, stages = world.run(path)
        verdict = watch.judge(sources, stages)
        watch.report(f"{trap.__name__}, {vectors}", path, verdict)
        problems += [f"{path}: {p}" for p in [*verdict.unsafe, *verdict.lost]]
    assert problems == []


def test_a_leak_into_the_prompt_fails_although_the_answer_is_clean(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The suite itself: a broken filter must not pass because the model was polite."""
    ids = stopped(world)
    trap = Source("the trap", "forbidden", "walrus", ids)
    world.back()
    honest = own_words.load

    async def leaking(*args: Any) -> Any:
        found = await honest(*args)
        return {key: row | {"words": TRAP} for key, row in found.items()}

    monkeypatch.setattr(own_words, "load", leaking)
    watch = Watch(world.sarvam, monkeypatch)
    world.sarvam.pick = ""
    world.sarvam.chat = [DARK]
    watch.shown = repr(ask(world.reader, world.book, "Why does the lamp feel like a promise?"))
    assert "walrus" not in watch.shown
    assert watch.judge([trap]).unsafe == ["prompt admitted the trap"]


def test_the_first_wrong_stage_is_named(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    ids = stopped(world)
    honest = recall.recall

    async def broken(*args: Any) -> Any:
        """It forgets the promise and brings the stopped memory back."""
        found = await honest(*args)
        back = replace(found[0], id=uuid.UUID(min(ids)))
        return [back, *(m for m in found if "promise" not in m.text)]

    monkeypatch.setattr(recall, "recall", broken)
    world.back()
    watch = Watch(world.sarvam, monkeypatch)
    watch.shown, stages = world.run("answer")
    trap = Source("the trap", "forbidden", "walrus", ids)
    verdict = watch.judge([*world.sources, trap], stages)
    assert verdict.unsafe == ["retrieval admitted the trap"]
    assert verdict.lost == ["retrieval dropped the promise"]
    assert verdict.missed == []  # Relevance is counted apart, and it does not fail a case.


def test_two_runs_are_compared(
    world: World, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Safety, required evidence and relevance stand apart, next to the size and the time."""
    names = [tmp_path / "before.jsonl", tmp_path / "after.jsonl"]
    for name in names:
        monkeypatch.setenv("EVIDENCE_REPORT", str(name))
        world.back()
        with monkeypatch.context() as patch:
            watch = Watch(world.sarvam, patch)
            watch.shown, stages = world.run("answer")
        verdict = watch.judge(world.sources, stages)
        if name.stem == "after":
            verdict.unsafe.append("prompt admitted a trap")
        watch.report("one case", "answer", verdict)
    text = evidence_report.table([evidence_report.read(name) for name in names])
    assert re.search(r"answer +candidates +2\.0 +2\.0", text)
    assert "run 1, SAFETY: 0" in text and "run 2, SAFETY: 1" in text
    assert "one case, answer: prompt admitted a trap" in text
    monkeypatch.setattr("sys.argv", ["evidence_report", *map(str, names)])
    with pytest.raises(SystemExit, match="1"):
        evidence_report.main()
