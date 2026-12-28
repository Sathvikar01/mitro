"""Memory evaluation in stages: one history, many questions, and a trace of every decision.

    python -m scripts.memory_lab CASES.json NOTES.json OUT.json [repeat] [--stores] [--pairs]
    python -m scripts.memory_lab CASES.json NOTES.json OUT.json --rescore

--stores stops after the consolidation. --pairs also answers each question without memory.
The format of the cases is in evals/memory/phase-6-1/SPEC.md. Needs TEST_DATABASE_URL and
SARVAM_API_KEY, like `memory_eval`, whose readers and sessions are used here.

To measure other code with this same script, run the file by its path (not with -m) and put the
other `backend` folder in PYTHONPATH. The summary names the code that ran. Then use --rescore
with this code, so that every result has the same scorer.
The score uses evidence ids only. No model judges here.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import statistics
import sys
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg

from mitro.ai import answers, prompts
from mitro.ai.answers import Question, answer_question
from mitro.ai.sarvam import CallLog, SarvamClient
from mitro.config import ROOT, Settings
from mitro.db import Database
from mitro.errors import ApiError
from mitro.ingestion import build_book, parse_file
from mitro.memory import recall
from mitro.memory.recall import list_memories
from scripts import memory_eval as base

FILES = {
    "alice": ("alices-adventures-in-wonderland.epub", 6),
    "home": ("the-home-and-the-world.txt", 4),
}
AT_ONCE = 8
# Seconds between two starts of a chat call, for all books together. The embedding service has
# its own limit: when the summary shows many failed embedding calls, use a slower pace.
PACE = float(os.environ.get("LAB_PACE", "1.05"))
_next_call = 0.0


class LabWorld(base.World):
    """`base.World` for any demo book. The vectors of the book are kept between runs."""

    def __init__(self, url: str, settings: Settings, book: str) -> None:
        self.url, self.name = url, book
        self.db = Database(url)
        self.sarvam = SarvamClient(settings)
        self.sarvam_off = SarvamClient(settings.model_copy(update={"memory_enabled": False}))
        self.passages: list[dict[str, Any]] = []
        self.ends: list[int] = []

    async def turn(self, calls: float = 1) -> None:
        global _next_call
        at = max(_next_call, time.perf_counter())
        _next_call = at + PACE * calls
        await asyncio.sleep(at - time.perf_counter())

    async def open(self) -> None:
        file, chapters = FILES[self.name]
        data = (ROOT / "demo-books" / file).read_bytes()
        parsed, file_format = parse_file(data, file)
        built = build_book(parsed, file_format, data, owner_id=None)
        self.book, self.passages = built.book["id"], built.passages
        self.ends = [c["last_seq"] for c in built.chapters]
        near = [p for p in built.passages if p["seq"] <= self.ends[chapters - 1]]
        vectors = await self.vectors([f"title: none | text: {p['content']}" for p in near])
        with psycopg.connect(self.url, autocommit=True) as conn, conn.cursor() as cursor:
            conn.execute((ROOT / "backend/tests/supabase_shim.sql").read_text(encoding="utf-8"))
            for script in sorted((ROOT / "supabase/migrations").glob("*.sql")):
                conn.execute(script.read_text(encoding="utf-8"))
            for table, rows in (
                ("books", [built.book]),
                ("chapters", built.chapters),
                ("passages", built.passages),
            ):
                names = list(rows[0])
                marks = ", ".join(["%s"] * len(names))
                cursor.executemany(
                    f"insert into {table} ({', '.join(names)}) values ({marks})",
                    [[row[name] for name in names] for row in rows],
                )
            cursor.executemany(
                "update passages set embedding = %s::extensions.vector where id = %s",
                [(json.dumps(v), p["id"]) for p, v in zip(near, vectors, strict=True)],
            )
        await self.db.pool.open()

    async def vectors(self, texts: list[str]) -> list[list[float]]:
        digest = hashlib.sha256("\n".join(texts).encode()).hexdigest()[:16]
        cache = Path(os.environ.get("LAB_CACHE", ".")) / f"vectors-{digest}.json"
        if not cache.exists():
            groups = [texts[i : i + 40] for i in range(0, len(texts), 40)]
            parts = await asyncio.gather(*(self.sarvam.embed(g, CallLog()) for g in groups))
            cache.write_text(json.dumps([v for part in parts for v in part]), encoding="utf-8")
        return json.loads(cache.read_text(encoding="utf-8"))


class Reader(base.Scripted):
    async def store(self) -> dict[str, Any]:
        for step in self.scenario["steps"]:
            if "session" in step:
                await self.session(self.reader, step["session"])
            elif "other_reader_session" in step:
                self.other = self.other or self.world.new_reader(self.scenario["chapters_read"])
                await self.session(self.other, step["other_reader_session"])
            else:
                await self.act(step)
        self.at = self.world.ends[self.scenario["chapters_read"] - 1]
        async with self.world.db.reader_tx(self.reader) as conn:
            stored = await list_memories(conn, self.reader)
        self.evidence = {
            str(m["id"]): sorted({self.key_of(e) for e in m["evidence"]}) for m in stored
        }
        return {
            "id": self.scenario["id"],
            "book": self.scenario["book"],
            "limit": self.at,
            "words": self.words,
            "memories": [
                {
                    "id": str(m["id"]),
                    "kind": m["kind"],
                    "text": m["text"],
                    "status": m["status"],
                    "evidence": self.evidence[str(m["id"])],
                }
                for m in stored
            ],
            "rejected": dict(self.reasons),
            "consolidation_seconds": self.seconds,
        }

    async def record(self, conn: Any, reader: UUID, session: UUID, entry: dict[str, Any]) -> UUID:
        if entry["type"] == "button" and entry.get("preset") not in ("explain", "translate"):
            entry = {**entry, "preset": "explain"}  # The app has only these two buttons.
        return await super().record(conn, reader, session, entry)

    async def ask(self, ask: dict[str, Any], sarvam: SarvamClient) -> dict[str, Any]:
        spot = self.world.find(ask["selection"]) if ask.get("selection") else None
        question = Question(
            text=ask["question"], answer_language=ask["language"], input_mode="text",
            selections=[spot] if spot else [], preset=None, transcript_event_id=None,
            session_id=None, key=uuid.uuid4().hex,
        )  # fmt: skip
        # Chat calls per question: 6.1, 6.1.1, and the version before them.
        calls = {"PICK_PROMPT": 2.5, "NOTE_CHECK_PROMPT": 1.5}
        await self.world.turn(next((n for p, n in calls.items() if hasattr(prompts, p)), 1))
        shown.pop(self.reader, None)
        started = time.perf_counter()
        try:
            answer = await answer_question(
                self.world.db, sarvam, self.reader, self.world.book, question
            )
        except ApiError as error:
            self.problems.append(f"{ask['id']}: {error.code}")
            return {"status": "failed", "error": error.code, "shown": [], "noted": []}
        found = shown.pop(self.reader, [])
        return {
            "status": answer["status"],
            "answer": answer["answer"],
            "quotes": [c["quote"] for c in answer["citations"]],
            "shown": [str(m.id) for m in found if not m.wish],
            "wishes": [str(m.id) for m in found if m.wish],
            # The reader's own words have no memory. The key of the event names them.
            "noted": [
                str(m["memory_id"]) if m["memory_id"] else f"event:{self.key_of(m)}"
                for m in answer["memories"]
                if m["note"]
            ],
            "notes": [m["note"] for m in answer["memories"] if m["note"]],
            "attempts": answer["attempts"],
            "seconds": round(time.perf_counter() - started, 3),
            "inr": answer["cost_inr"],
        }

    async def costs(self) -> list[dict[str, Any]]:
        async with self.world.db.reader_tx(self.reader) as conn:
            return await (
                await conn.execute(
                    "select service, prompt_version, count(*)::int as calls,"
                    " sum(cost_inr)::float as inr, sum(input_tokens)::int as input_tokens,"
                    " sum(output_tokens)::int as output_tokens,"
                    " count(*) filter (where status <> 'ok')::int as failed,"
                    " count(*) filter (where error_code ~ 'limit|429|quota')::int as limited,"
                    " count(*) filter (where status = 'error')::int as outages"
                    " from model_calls where reader_id = %s group by 1, 2",
                    (self.reader,),
                )
            ).fetchall()


shown: dict[UUID, list[Any]] = {}  # What the model saw for the last question of each reader.
_recall = recall.recall


async def _watched(conn: Any, reader: UUID, *rest: Any) -> Any:
    shown[reader] = await _recall(conn, reader, *rest)
    return shown[reader]


def keys(names: list[str]) -> set[str]:
    return {name.removeprefix("correction:") for name in names}


def fits(memory: dict[str, Any], fact: dict[str, Any]) -> bool:
    return memory["kind"] in fact["kinds"] and bool(
        keys(memory["evidence"]) & keys(fact["evidence"])
    )


def score(results: list[dict[str, Any]], notes: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Each stage counts only what the stage before gave it."""
    store: Counter[str] = Counter()
    use: Counter[str] = Counter()
    split: dict[str, Counter[str]] = {}
    seconds: list[float] = []
    for result in results:
        note = notes[result["id"]]
        active = {m["id"]: m for m in result["memories"] if m["status"] == "active"}
        kept = list(active.values())
        missing = [f for f in note["expected"] if not any(fits(m, f) for m in kept)]
        allowed = [*note["expected"], *note["acceptable"]]
        extra = [m["text"] for m in kept if not any(fits(m, f) for f in allowed)]
        store["expected"] += len(note["expected"])
        store["found"] += len(note["expected"]) - len(missing)
        store["active"] += len(kept)
        store["allowed"] += len(kept) - len(extra)
        result["check"] = {"missing": [f["fact"] for f in missing], "extra": extra}
        labels = {a["id"]: a for a in note["asks"]}
        for ask in result.get("asks", []):
            label = labels[ask["id"]]
            right = {i for i, m in active.items() if keys(m["evidence"]) & keys(label["relevant"])}
            near = {i for i, m in active.items() if keys(m["evidence"]) & keys(label["tolerated"])}
            right |= {f"event:{key}" for key in keys(label["relevant"])}
            near |= {f"event:{key}" for key in keys(label["tolerated"])}
            for answer in ask["with_memory"]:
                if answer["status"] == "failed":
                    # No answer is not a clean answer. It is counted alone.
                    use.update({"failed": 1, f"{label['use']}_failed": 1})
                    continue
                seen, noted = set(answer["shown"]), set(answer["noted"])
                row = {
                    f"{label['use']}": 1,
                    f"{label['use']}_shown_wrong": bool(seen - right - near),
                    f"{label['use']}_noted_wrong": bool(noted - right - near),
                    "notes": len(noted),
                    "notes_right": len(noted & right),
                    "notes_wrong": len(noted - right - near),
                }
                if label["use"] == "must":
                    row |= {
                        "must_stored": any(not i.startswith("event:") for i in right),
                        "must_shown": bool(right & seen),
                        "must_noted": bool(right & noted),
                    }
                use.update({k: int(v) for k, v in row.items()})
                part = split.setdefault(f"{ask['language']} {result['book']}", Counter())
                part.update({k: int(v) for k, v in row.items() if k.startswith("must")})
                seconds.append(answer["seconds"])
    out: dict[str, Any] = {"store": dict(store), "answers": dict(use)}
    if seconds:
        cuts = _cuts(seconds)
        out["seconds"] = {"p50": round(cuts[9], 3), "p95": round(cuts[18], 3)}
        out["split"] = {k: dict(v) for k, v in sorted(split.items())}
    costs: dict[str, Counter[str]] = {}
    for row in (c for r in results for c in r.get("costs", [])):
        part = costs.setdefault(
            f"{row['service']} {row['prompt_version'] or ''}".strip(), Counter()
        )
        part.update({k: v or 0 for k, v in row.items() if k not in ("service", "prompt_version")})
    out["costs"] = {k: {n: round(x, 4) for n, x in v.items()} for k, v in costs.items()}
    out["consolidation_seconds"] = [
        round(x, 2) for x in _cuts([s for r in results for s in r["consolidation_seconds"]])[9::9]
    ]
    out["problems"] = {r["id"]: r["problems"] for r in results if r.get("problems")}
    out["rejected"] = dict(sum((Counter(r["rejected"]) for r in results), Counter()))
    return out


def _cuts(values: list[float]) -> list[float]:
    """The 5% steps of the values. One value alone is every step, and no value is zero."""
    return statistics.quantiles(values if len(values) > 1 else values * 2 or [0, 0], n=20)


async def run(cases: list[dict[str, Any]], repeat: int, flags: set[str]) -> list[dict[str, Any]]:
    server = os.environ["TEST_DATABASE_URL"]
    settings = Settings(daily_call_limit=100_000, minute_call_limit=100_000,
                        daily_spend_limit_inr=1_000)  # fmt: skip
    worlds, names = {}, {}
    for book in sorted({c["book"] for c in cases}):
        names[book] = f"lab_{uuid.uuid4().hex[:10]}"
        with psycopg.connect(server, autocommit=True) as conn:
            conn.execute(f'create database "{names[book]}"')
        url = psycopg.conninfo.make_conninfo(server, dbname=names[book])
        worlds[book] = LabWorld(url, settings, book)
    answers.recall.recall = _watched
    turn = asyncio.Semaphore(AT_ONCE)

    async def one(case: dict[str, Any]) -> dict[str, Any]:
        async with turn:
            world = worlds[case["book"]]
            reader = Reader(world, case)
            result = await reader.store()
            if "--stores" not in flags:
                result["asks"] = []
                for ask in case["asks"]:
                    row = {**ask, "with_memory": []}
                    for _ in range(repeat):
                        row["with_memory"].append(await reader.ask(ask, world.sarvam))
                    if "--pairs" in flags:
                        row["without_memory"] = [
                            await reader.ask(ask, world.sarvam_off) for _ in range(repeat)
                        ]
                    result["asks"].append(row)
            result |= {"costs": await reader.costs(), "problems": reader.problems}
            return result

    try:
        await asyncio.gather(*(w.open() for w in worlds.values()))
        return list(await asyncio.gather(*(one(c) for c in cases)))
    finally:
        for book, world in worlds.items():
            await world.close()
            with psycopg.connect(server, autocommit=True) as conn:
                conn.execute(f'drop database "{names[book]}" with (force)')


def main() -> None:
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) not in (3, 4):
        raise SystemExit(__doc__)
    cases = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    notes = {n["id"]: n for n in json.loads(Path(args[1]).read_text(encoding="utf-8"))}
    dump = {"ensure_ascii": False, "indent": 1, "default": str}
    if "--rescore" in flags:
        saved = json.loads(Path(args[2]).read_text(encoding="utf-8"))
        saved["summary"] |= score(saved["results"], notes)
        Path(args[2]).write_text(json.dumps(saved, **dump), encoding="utf-8", newline="\n")
        return print(json.dumps(saved["summary"], ensure_ascii=False))
    started = time.perf_counter()
    # psycopg cannot use the default event loop of Windows.
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    results = asyncio.run(run(cases, int([*args, "1"][3]), flags), loop_factory=factory)
    summary = {
        "code": Path(answers.__file__).parents[3].name,
        "prompts": [
            prompts.DREAM_PROMPT,
            prompts.MEMORY_ANSWER_PROMPT,
            getattr(prompts, "PICK_PROMPT", None),
            getattr(prompts, "FITS_PROMPT", None),
            getattr(prompts, "NOTE_CHECK_PROMPT", None),
        ],
        "total_seconds": round(time.perf_counter() - started, 1),
        **score(results, notes),
    }
    Path(args[2]).write_text(
        json.dumps({"summary": summary, "results": results}, **dump), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
