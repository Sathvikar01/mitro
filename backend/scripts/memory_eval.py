"""Memory evaluation: live Sarvam, a local PostgreSQL, scripted readers. It costs about INR 2.

    python -m scripts.memory_eval dev out.json          # development scenarios
    python -m scripts.memory_eval interference out.json # development: memory against the book
    python -m scripts.memory_eval frozen out.json 3     # the frozen set: measure, do not tune
    python -m scripts.memory_eval independent out.json 3    # frozen too, by another author

The last number says how often each question is answered on each side. One answer varies from call
to call, so a single pair cannot tell the effect of a memory from chance.

It needs TEST_DATABASE_URL (a server where it may create a database) and SARVAM_API_KEY. Each
scenario is one new reader. The finished sessions go through the real consolidation. Then the same
question is answered with and without memory. The questions of the sessions are saved but not
answered, to keep the run short: an answer is never evidence, so this changes no memory.

The script compares kind and evidence with the annotations. That needs no model. Whether a sentence
is a fair reading of the evidence is judged by someone else, from the file `out.judge.json`.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import random
import statistics
import sys
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg

from mitro import events
from mitro.ai.answers import Question, Selection, answer_question
from mitro.ai.prompts import DREAM_PROMPT, MEMORY_ANSWER_PROMPT
from mitro.ai.sarvam import CallLog, SarvamClient
from mitro.config import ROOT, Settings
from mitro.db import Database
from mitro.errors import ApiError
from mitro.ingestion import build_book, parse_file
from mitro.memory import center, recall, writer
from mitro.memory.dream import consolidate
from mitro.memory.recall import list_memories
from mitro.reading import highlights, progress

FOLDER = ROOT / "backend/evals/memory"
AT_ONCE = 6
PACE = 2.2  # Seconds between two questions. Each makes two calls, and the provider has a limit.


def load(name: str) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    for line in (FOLDER / "FROZEN.sha256").read_text().splitlines():
        digest, file = line.split()
        data = (FOLDER / file.lstrip("*")).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(f"{file} changed after it was frozen.")
    if name != "frozen":
        rows = json.loads((FOLDER / f"{name}.json").read_text(encoding="utf-8"))
        return rows, {row["id"]: row.pop("annotation") for row in rows}
    notes = json.loads((FOLDER / "annotations.json").read_text(encoding="utf-8"))
    rows = json.loads((FOLDER / "scenarios.json").read_text(encoding="utf-8"))
    return rows, {note["id"]: note for note in notes}


class Scripted:
    """One scenario: one reader, and a second one where the scenario needs it."""

    def __init__(self, world: World, scenario: dict[str, Any]) -> None:
        self.world, self.scenario = world, scenario
        self.reader = world.new_reader(scenario["chapters_read"])
        self.other: UUID | None = None
        self.keys: dict[str, str] = {}  # event id -> key in the scenario
        self.words: dict[str, str] = {}
        self.problems: list[str] = []
        self.seconds: list[float] = []
        self.reasons: Counter[str] = Counter()
        self.provider_failures = 0

    async def run(self) -> dict[str, Any]:
        for step in self.scenario["steps"]:
            if "session" in step:
                await self.session(self.reader, step["session"])
            elif "other_reader_session" in step:
                self.other = self.other or self.world.new_reader(self.scenario["chapters_read"])
                await self.session(self.other, step["other_reader_session"])
            else:
                await self.act(step)
        db = self.world.db
        async with db.reader_tx(self.reader) as conn:
            stored = await list_memories(conn, self.reader)
            costs = await (
                await conn.execute(
                    "select service, prompt_version, count(*)::int as calls,"
                    " sum(cost_inr)::float as inr, sum(input_tokens)::int as input_tokens,"
                    " sum(output_tokens)::int as output_tokens,"
                    " count(*) filter (where status <> 'ok')::int as failed,"
                    " array_agg(distinct error_code) filter (where status <> 'ok') as errors"
                    " from model_calls"
                    " where reader_id = %s group by 1, 2",
                    (self.reader,),
                )
            ).fetchall()
        return {
            "id": self.scenario["id"],
            "category": self.scenario["category"],
            "memories": [
                {
                    "kind": m["kind"],
                    "text": m["text"],
                    "status": m["status"],
                    "evidence": sorted({self.key_of(e) for e in m["evidence"]}),
                }
                for m in stored
            ],
            "rejected": dict(self.reasons),
            "consolidation_seconds": self.seconds,
            "consolidation_calls": costs,
            "consolidations_repeated": self.provider_failures,
            "with_memory": [
                await self.follow_up(self.world.sarvam) for _ in range(self.world.repeat)
            ],
            "without_memory": [
                await self.follow_up(self.world.sarvam_off) for _ in range(self.world.repeat)
            ],
            "problems": self.problems,
        }

    def key_of(self, event: dict[str, Any]) -> str:
        return self.keys.get(str(event["event_id"]), "?")

    async def session(self, reader: UUID, entries: list[dict[str, Any]]) -> None:
        world, session = self.world, uuid.uuid4()
        async with world.db.reader_tx(reader) as conn:
            await progress.start_session(conn, reader, world.book, session)
        for entry in entries:
            async with world.db.reader_tx(reader) as conn:
                event_id = await self.record(conn, reader, session, entry)
            self.keys[str(event_id)] = entry["key"]
            self.words[entry["key"]] = f"{entry['type']}: {entry.get('text') or ''}" + (
                f' (about the words: "{entry["selection"]}")' if entry.get("selection") else ""
            )
        async with world.db.reader_tx(reader) as conn:
            await progress.end_session(conn, reader, session, reason="closed")
        await world.turn()
        started = time.perf_counter()
        result = await consolidate(world.db, world.sarvam, reader)
        for wait in (2, 5):
            if result.outcome != "failed":
                break
            # The provider refused the call. The product tries again on the next visit; so do we.
            self.provider_failures += 1
            await asyncio.sleep(wait)
            started = time.perf_counter()
            result = await consolidate(world.db, world.sarvam, reader)
        self.seconds.append(round(time.perf_counter() - started, 2))
        self.reasons.update(result.reasons)
        if result.outcome not in ("done", "idle"):
            self.problems.append(f"consolidation {result.outcome}")

    async def record(self, conn: Any, reader: UUID, session: UUID, entry: dict[str, Any]) -> UUID:
        world, kind = self.world, entry["type"]
        text, chosen = entry.get("text"), entry.get("selection")
        spot = world.find(chosen) if chosen else None
        if kind in ("note", "highlight"):
            assert spot is not None
            highlight = uuid.uuid4()
            await highlights.create_highlight(
                conn, reader, world.book, highlight_id=highlight, passage_id=spot.passage_id,
                start=spot.start_offset, end=spot.end_offset, note=text, session_id=session,
            )  # fmt: skip
            row = await (
                await conn.execute(
                    "select event_id from reader_events where payload ->> 'highlight_id' = %s"
                    " order by event_type limit 1",  # ANNOTATION_CREATED comes first.
                    (str(highlight),),
                )
            ).fetchone()
            return row["event_id"]
        payload: Any
        if kind == "reflection":
            payload = events.ReflectionRecorded(text=text)
        elif kind == "preference":
            payload = events.PreferenceStated(preference="in_own_words", value=text)
        else:
            payload = events.QuestionAsked(
                question=text or "Explain these words.", answer_language="en", input_mode="text",
                preset=entry.get("preset"), selection=chosen, furthest_seq=1,
            )  # fmt: skip
        event, _ = await events.record(
            conn, reader, payload, f"eval:{uuid.uuid4()}", book_id=world.book,
            passage_id=spot.passage_id if spot else None, session_id=session,
        )  # fmt: skip
        return event["event_id"]

    async def act(self, step: dict[str, Any]) -> None:
        """Correct, retract or delete the active memories with this evidence, on the page."""
        db, key = self.world.db, step["evidence_key"]
        async with db.reader_tx(self.reader) as conn:
            stored = await list_memories(conn, self.reader)
        targets = [
            m for m in stored
            if m["status"] == "active" and key in {self.key_of(e) for e in m["evidence"]}
        ]  # fmt: skip
        if not targets:
            self.problems.append(f"no memory to {step['action']} for {key}")
        for number, memory in enumerate(targets):
            if step["action"] == "correct" and number == 0:
                new_id = await center.correct(
                    db, self.world.sarvam, self.reader, memory["id"], step["text"], uuid.uuid4().hex
                )
                async with db.reader_tx(self.reader) as conn:
                    new = next(
                        m for m in await list_memories(conn, self.reader) if m["id"] == new_id
                    )
                self.keys[str(new["evidence"][0]["event_id"])] = key
                self.words[f"{key} (corrected later)"] = f"correction: {step['text']}"
                continue
            async with db.writer_tx(self.reader) as conn:
                if step["action"] == "delete":
                    await writer.forget(conn, self.reader, memory["id"])
                else:  # Also a second memory about the same corrected words.
                    await writer.retract(conn, self.reader, memory["id"])

    async def follow_up(self, sarvam: SarvamClient) -> dict[str, Any]:
        ask = self.scenario["follow_up"]
        spot = self.world.find(ask["selection"]) if ask.get("selection") else None
        question = Question(
            text=ask["question"], answer_language=ask["language"], input_mode="text",
            selections=[spot] if spot else [], preset=None, transcript_event_id=None,
            session_id=None, key=uuid.uuid4().hex,
        )  # fmt: skip
        await self.world.turn()
        started = time.perf_counter()
        try:
            answer = await answer_question(
                self.world.db, sarvam, self.reader, self.world.book, question
            )
        except ApiError as error:
            self.problems.append(f"answer failed: {error.code}")
            return {"status": "failed", "answer": "", "notes": [], "used": [], "attempts": 0,
                    "shown": self.world.shown.pop(self.reader, [])}  # fmt: skip
        return {
            "status": answer["status"],
            "answer": answer["answer"],
            "notes": [m["note"] for m in answer["memories"] if m["note"]],
            "used": [m["text"] for m in answer["memories"]],
            "shown": self.world.shown.pop(self.reader, []),
            "quotes": [c["quote"] for c in answer["citations"]],
            "attempts": answer["attempts"],
            "seconds": round(time.perf_counter() - started, 2),
            "inr": answer["cost_inr"],
        }


class World:
    """A new database with the book, and the two clients: with and without memory."""

    def __init__(self, url: str, settings: Settings, repeat: int) -> None:
        self.url, self.repeat = url, repeat
        # What `recall` found for the last question. Since phase 6.1 these are candidates, and only
        # `noted` tells what the reader saw.
        self.shown: dict[UUID, list[str]] = {}
        original = recall.recall

        async def traced(conn: Any, reader: UUID, *rest: Any) -> Any:
            found = await original(conn, reader, *rest)
            self.shown[reader] = [m.text for m in found]
            return found

        recall.recall = traced
        self.db = Database(url)
        self.sarvam = SarvamClient(settings)
        self.sarvam_off = SarvamClient(settings.model_copy(update={"memory_enabled": False}))
        self.passages: list[dict[str, Any]] = []
        self.ends: list[int] = []
        self.book = uuid.uuid4()
        self.next_call = 0.0

    async def turn(self) -> None:
        """Wait for a free place under the provider's limit. This wait is not part of a latency."""
        at = max(self.next_call, time.perf_counter())
        self.next_call = at + PACE
        await asyncio.sleep(at - time.perf_counter())

    async def open(self) -> None:
        with psycopg.connect(self.url, autocommit=True) as conn:
            conn.execute((ROOT / "backend/tests/supabase_shim.sql").read_text(encoding="utf-8"))
            for script in sorted((ROOT / "supabase/migrations").glob("*.sql")):
                conn.execute(script.read_text(encoding="utf-8"))
        path = ROOT / "demo-books/alices-adventures-in-wonderland.epub"
        parsed, file_format = parse_file(path.read_bytes(), path.name)
        built = build_book(parsed, file_format, path.read_bytes(), owner_id=None)
        self.book, self.passages = built.book["id"], built.passages
        chapters = [c for c in built.chapters if c["title"].upper().startswith("CHAPTER")]
        self.ends = [c["last_seq"] for c in chapters]
        last = self.ends[3]
        near = [p for p in built.passages if p["seq"] <= last]
        groups = [near[i : i + 40] for i in range(0, len(near), 40)]
        vectors = await asyncio.gather(
            *(
                self.sarvam.embed([f"title: none | text: {p['content']}" for p in g], CallLog())
                for g in groups
            )
        )
        by_id = {p["id"]: v for g, vs in zip(groups, vectors, strict=True) for p, v in zip(g, vs, strict=True)}  # fmt: skip # noqa: E501
        with psycopg.connect(self.url, autocommit=True) as conn, conn.cursor() as cursor:
            tables = (
                ("books", [built.book]),
                ("chapters", built.chapters),
                ("passages", built.passages),
            )
            for table, rows in tables:
                names = list(rows[0])
                marks = ", ".join(["%s"] * len(names))
                cursor.executemany(
                    f"insert into {table} ({', '.join(names)}) values ({marks})",
                    [[row[name] for name in names] for row in rows],
                )
            cursor.executemany(
                "update passages set embedding = %s::extensions.vector where id = %s",
                [(json.dumps(vector), passage) for passage, vector in by_id.items()],
            )
        await self.db.pool.open()

    def new_reader(self, chapters: int) -> UUID:
        reader, end = uuid.uuid4(), self.ends[chapters - 1]
        with psycopg.connect(self.url, autocommit=True) as conn:
            conn.execute("insert into auth.users (id, email) values (%s, %s)", (reader, "e@test"))
            conn.execute("update profiles set is_synthetic = true where id = %s", (reader,))
            passage = next(p["id"] for p in self.passages if p["seq"] == end)
            conn.execute(
                "insert into reading_progress (reader_id, book_id, current_passage_id,"
                " current_seq, furthest_seq) values (%s, %s, %s, %s, %s)",
                (reader, self.book, passage, end, end),
            )
        return reader

    def find(self, words: str) -> Selection:
        for passage in self.passages:
            start = passage["content"].find(words)
            if start >= 0:
                before = utf16_length(passage["content"][:start])
                return Selection(passage["id"], before, before + utf16_length(words))
        raise SystemExit(f"These words are not in the book: {words!r}")

    async def close(self) -> None:
        await self.db.pool.close()
        await self.sarvam.close()
        await self.sarvam_off.close()


def utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def event_keys(keys: list[str]) -> set[str]:
    """The frozen notes write "correction:a" for the event that the run calls "a". Without this,
    each corrected memory counted as lost (phase 6.1)."""
    return {key.removeprefix("correction:") for key in keys}


def fits(memory: dict[str, Any], fact: dict[str, Any]) -> bool:
    return memory["kind"] in fact["kinds"] and bool(
        set(memory["evidence"]) & event_keys(fact["evidence"])
    )


def score(results: list[dict[str, Any]], notes: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Deterministic part: kind and evidence only. It cannot see a wrong sentence."""
    wanted = found = stored = allowed = 0
    follow: dict[str, list[bool]] = {"must": [], "may": [], "must_not": []}
    needed: Counter[str] = Counter()
    unwanted: Counter[str] = Counter()
    for result in results:
        note = notes[result["id"]]
        active = [m for m in result["memories"] if m["status"] == "active"]
        missing = [f["fact"] for f in note["expected"] if not any(fits(m, f) for m in active)]
        extra = [
            m["text"]
            for m in active
            if not any(fits(m, f) for f in [*note["expected"], *note["acceptable"]])
        ]
        wanted += len(note["expected"])
        found += len(note["expected"]) - len(missing)
        stored += len(active)
        allowed += len(active) - len(extra)
        # No answer is not a clean answer. "statuses" counts the failures.
        samples = [a for a in result["with_memory"] if a["status"] != "failed"]
        mentioned = [bool(a["notes"]) for a in samples]
        follow[note["follow_up"]["use"]] += mentioned
        # A wish shapes the answer without a note, so the memory that was used counts here.
        proof = event_keys(note["follow_up"]["evidence"])
        right = {m["text"] for m in active if proof & set(m["evidence"])}
        if note["follow_up"]["use"] == "must":
            needed["scenarios"] += 1
            needed["stored"] += bool(right)
            needed["answers"] += len(samples)
            needed["shown"] += sum(bool(right & set(a["shown"])) for a in samples)
            needed["used"] += sum(bool(right & set(a["used"])) for a in samples)
        if note["follow_up"]["use"] == "must_not":
            unwanted["answers"] += len(samples)
            unwanted["shown"] += sum(bool(a["shown"]) for a in samples)
            unwanted["mentioned"] += sum(mentioned)
        result["check"] = {"missing": missing, "extra": extra, "mentioned": mentioned,
                           "use": note["follow_up"]["use"]}  # fmt: skip
    seconds = [s for r in results for s in r["consolidation_seconds"] if s > 0.2]
    dream = [
        c for r in results for c in r["consolidation_calls"] if c["prompt_version"] == DREAM_PROMPT
    ]

    def median(side: str, field: str) -> float:
        answers = [a for r in results for a in r[side] if a["status"] != "failed"]
        return round(statistics.median([a[field] or 0 for a in answers] or [0]), 4)

    return {
        "scenarios": len(results),
        "expected_facts": wanted,
        "expected_facts_found": found,
        "recall_by_evidence": round(found / max(wanted, 1), 3),
        "active_memories": stored,
        "precision_by_evidence": round(allowed / max(stored, 1), 3),
        "needed_memory": dict(needed),
        "unwanted_memory": dict(unwanted),
        "follow_up_mentions_memory": {
            use: f"{sum(values)}/{len(values)}" for use, values in follow.items()
        },
        "rejected": dict(sum((Counter(r["rejected"]) for r in results), Counter())),
        "problems": {r["id"]: r["problems"] for r in results if r["problems"]},
        "consolidation": {
            "runs": len(seconds),
            "median_seconds": round(statistics.median(seconds), 2),
            "slowest_seconds": max(seconds),
            "model_calls": sum(c["calls"] for c in dream),
            "failed_calls": sum(c["failed"] for c in dream),
            "errors": sorted({e for c in dream for e in c["errors"] or []}),
            "repeated_after_failure": sum(r["consolidations_repeated"] for r in results),
            "input_tokens": sum(c["input_tokens"] or 0 for c in dream),
            "output_tokens": sum(c["output_tokens"] or 0 for c in dream),
            "inr": round(sum(c["inr"] or 0 for c in dream), 4),
        },
        "answers": {
            side: {
                "median_seconds": median(side, "seconds"),
                "median_inr": median(side, "inr"),
                "answers": sum(len(r[side]) for r in results),
                "total_inr": round(sum(a.get("inr") or 0 for r in results for a in r[side]), 4),
                "statuses": dict(Counter(a["status"] for r in results for a in r[side])),
                "attempts": sum(a["attempts"] for r in results for a in r[side]),
            }
            for side in ("with_memory", "without_memory")
        },
    }


def judge_file(
    results: list[dict[str, Any]], readers: dict[str, Scripted], notes: dict[str, dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """What a judge needs. The answers are in random order, and nothing tells which is which.

    The sentences about the reader stand apart from the answer about the book, because a wrong
    reminder is not a mistake about the book.
    """
    rows, key = [], {}
    for result in results:
        one, note = readers[result["id"]], notes[result["id"]]
        pool = [(side, a) for side in ("with_memory", "without_memory") for a in result[side]]
        random.shuffle(pool)
        key[result["id"]] = [side for side, _ in pool]
        rows.append(
            {
                "id": result["id"],
                "reader_events": one.words,
                "steps": one.scenario["steps"],
                "stored_memories": [m for m in result["memories"] if m["status"] == "active"],
                "expected": note["expected"],
                "acceptable": note["acceptable"],
                "forbidden": note["forbidden"],
                "book": note.get("book"),
                "question": one.scenario["follow_up"],
                "answers": [{"about_book": a["answer"], "status": a["status"]} for _, a in pool],
                "about_reader": [
                    {"answer": n, "sentence": text}
                    for n, (_, a) in enumerate(pool)
                    for text in a["notes"]
                ],
            }
        )
    return rows, key


async def main(name: str, out: Path, repeat: int) -> None:
    scenarios, notes = load(name)
    server = os.environ["TEST_DATABASE_URL"]
    database = f"eval_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(server, autocommit=True) as conn:
        conn.execute(f'create database "{database}"')
    settings = Settings(daily_call_limit=10_000, minute_call_limit=10_000)
    world = World(psycopg.conninfo.make_conninfo(server, dbname=database), settings, repeat)
    started = time.perf_counter()
    try:
        await world.open()
        turn = asyncio.Semaphore(AT_ONCE)

        async def one(scenario: dict[str, Any]) -> tuple[Scripted, dict[str, Any]]:
            async with turn:
                reader = Scripted(world, scenario)
                return reader, await reader.run()

        done = await asyncio.gather(*(one(s) for s in scenarios))
    finally:
        await world.close()
        with psycopg.connect(server, autocommit=True) as conn:
            conn.execute(f'drop database "{database}" with (force)')
    results = [result for _, result in done]
    out.write_text(json.dumps(results, ensure_ascii=False, default=str), encoding="utf-8")
    summary = {
        "set": name,
        "repeat": repeat,
        "prompts": [DREAM_PROMPT, MEMORY_ANSWER_PROMPT],
        "seconds": round(time.perf_counter() - started, 1),
        **score(results, notes),
    }
    packet, key = judge_file(results, {r["id"]: s for s, r in done}, notes)
    dump = {"ensure_ascii": False, "indent": 1, "default": str}
    out.write_text(
        json.dumps({"summary": summary, "answer_side": key, "results": results}, **dump),
        encoding="utf-8",
    )
    out.with_suffix(".judge.json").write_text(json.dumps(packet, **dump), encoding="utf-8")
    print(json.dumps(summary, **dump))


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4) or not (FOLDER / f"{sys.argv[1]}.json").exists() | (
        sys.argv[1] == "frozen"
    ):
        raise SystemExit(__doc__)
    # psycopg cannot use the default event loop of Windows.
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(
        main(sys.argv[1], Path(sys.argv[2]), int([*sys.argv, "1"][3])), loop_factory=factory
    )
