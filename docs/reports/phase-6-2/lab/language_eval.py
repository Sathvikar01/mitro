"""The same question in seven forms: English, Kannada, Hindi, mixed, and in Latin letters.

    python -m scripts.language_eval CASES.json OUT.json [--forms en,kn] [--audio DIR] [--repeat N]

Code decides here only what needs no reading: the status, and whether the right passages were found.
Whether an answer is true needs a judge. With `--audio`, DIR/<id>-<form>.wav is transcribed first,
so the text row and the voice row of a question differ only in the recogniser.
Needs TEST_DATABASE_URL and SARVAM_API_KEY.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import os
import statistics
import time
import uuid
import wave
from collections import Counter
from contextvars import ContextVar
from pathlib import Path
from typing import Any

import psycopg

from scripts import memory_lab as lab
from scripts.companion_eval import SAME
from scripts.memory_eval import utf16_length
from serene_reads.ai import retrieval
from serene_reads.ai.answers import Question, Selection, answer_question
from serene_reads.ai.sarvam import CallLog, SarvamError
from serene_reads.config import Settings
from serene_reads.errors import ApiError
from serene_reads.reading import progress

FORMS = ("en", "kn", "hi", "kn-en", "hi-en", "kn-latn", "hi-latn")
RIGHT = {
    "absent": {"not_in_text"},
    "spoiler": {"declined_spoiler", "not_in_text"},
    "own": {"from_memory"},
}
_seen: ContextVar[dict[str, Any]] = ContextVar("seen")


def watch() -> None:
    """Keep the query and the passages of the question that this task asks."""
    prepare, search = retrieval.prepare_query, retrieval.search

    async def prepared(*args: Any, **more: Any) -> Any:
        query = await prepare(*args, **more)
        _seen.get()["english"] = query.english
        return query

    async def searched(*args: Any, **more: Any) -> Any:
        passages = await search(*args, **more)
        _seen.get()["passages"] = [p.seq for p in passages]
        return passages

    retrieval.prepare_query, retrieval.search = prepared, searched  # type: ignore[assignment]


def seq_of(world: Any, words: str) -> int:
    clean = " ".join(words.split())
    return next(p["seq"] for p in world.passages if clean in " ".join(p["content"].split()))


def select(world: Any, words: str) -> Selection:
    plain = words.translate(SAME)
    passage = next(p for p in world.passages if plain in p["content"].translate(SAME))
    before = utf16_length(passage["content"].translate(SAME).partition(plain)[0])
    return Selection(passage["id"], before, before + utf16_length(words))


async def one(world: Any, case: dict[str, Any], form: str, audio: Path | None) -> dict[str, Any]:
    language = form[:2]
    reader = lab.Reader(world, {"id": case["id"], "chapters_read": 1})
    session = uuid.uuid4()
    with psycopg.connect(world.url, autocommit=True) as conn:
        conn.execute(
            "update reading_progress set furthest_seq = %s where reader_id = %s",
            (seq_of(world, case["place"]), reader.reader),
        )
    async with world.db.reader_tx(reader.reader) as conn:
        await progress.start_session(conn, reader.reader, world.book, session)
        for event in case["events"]:
            entry = {"type": "reflection", "text": event["text"], "selection": None}
            await reader.record(conn, reader.reader, session, entry)
    asked, seen = case["forms"][form], {}
    _seen.set(seen)
    row = {k: case[k] for k in ("id", "book", "kind", "reference", "wrong")}
    row |= {"form": form, "question": asked}
    # The service limits the calls: one more for a question that is not in English.
    await world.turn((case["kind"] == "own") + (1 if form == "en" else 2))
    if audio:
        data = (audio / f"{case['id']}-{form}.wav").read_bytes()
        with wave.open(str(audio / f"{case['id']}-{form}.wav")) as sound:
            seconds = sound.getnframes() / sound.getframerate()
        started = time.perf_counter()
        try:
            heard = await world.sarvam.transcribe(data, "audio/wav", seconds, CallLog(), hint=None)
        except SarvamError as error:
            return row | {"status": f"stt_{error.code}", "answer": "", "found": 0, "of": 0}
        asked = heard.text
        row |= {
            "heard": asked,
            "heard_language": heard.language,
            "stt_seconds": round(time.perf_counter() - started, 3),
        }
    marked = [select(world, case["selection"])] if case.get("selection") else []
    question = Question(asked[:600], language, "text", marked, None, None, None, uuid.uuid4().hex)
    started = time.perf_counter()
    try:
        answer = await answer_question(world.db, world.sarvam, reader.reader, world.book, question)
        row |= {
            "status": answer["status"],
            "answer": answer["answer"],
            "quotes": [c["quote"] for c in answer["citations"]],
            "notes": [m["note"] for m in answer["memories"] if m["note"]],
        }
    except ApiError as error:
        row |= {"status": error.code, "answer": "", "quotes": [], "notes": []}
    with psycopg.connect(world.url, autocommit=True) as conn:
        made = conn.execute(
            "select coalesce(prompt_version, service), status, error_code, latency_ms, cost_inr"
            " from model_calls where reader_id = %s order by created_at",
            (reader.reader,),
        ).fetchall()
    row["made"] = [(name, code or status, ms) for name, status, code, ms, _ in made]
    row["calls"] = sum("_v" in name and status != "error" for name, status, *_ in made)
    row["inr"] = float(sum(cost or 0 for *_, cost in made))
    needed = [seq_of(world, words) for words in case["evidence"]]
    passages = seen.get("passages", [])
    return row | {
        "seconds": round(time.perf_counter() - started, 3),
        "english": seen.get("english"),
        "found": sum(seq in passages for seq in needed),
        "of": len(needed),
    }


async def run(cases: list[dict[str, Any]], forms: list[str], audio: Path | None) -> list[Any]:
    server = os.environ["TEST_DATABASE_URL"]

    async def book(name: str) -> list[dict[str, Any]]:
        database = f"lab_{uuid.uuid4().hex[:10]}"
        with psycopg.connect(server, autocommit=True) as conn:
            conn.execute(f'create database "{database}"')
        url = psycopg.conninfo.make_conninfo(server, dbname=database)
        world = lab.LabWorld(url, Settings(), name)
        gate = asyncio.Semaphore(lab.AT_ONCE)

        async def limited(case: dict[str, Any], form: str) -> dict[str, Any]:
            async with gate:
                return await one(world, case, form, audio)

        try:
            await world.open()
            mine = [c for c in cases if c["book"] == name]
            # Form by form, so that a slow minute of the service touches every form.
            return list(await asyncio.gather(*(limited(c, f) for c in mine for f in forms)))
        finally:
            await world.close()
            with psycopg.connect(server, autocommit=True) as conn:
                conn.execute(f'drop database "{database}" with (force)')

    parts = await asyncio.gather(*(book(name) for name in sorted({c["book"] for c in cases})))
    return [row for part in parts for row in part]


def summary(rows: list[dict[str, Any]]) -> None:
    for form in [*dict.fromkeys(r["form"] for r in rows), "all"]:
        mine = [r for r in rows if form in ("all", r["form"])]
        told = [r for r in mine if r["of"]]
        seconds = [r["seconds"] for r in mine if "seconds" in r]
        good = sum(r["status"] in RIGHT.get(r["kind"], {"answered"}) for r in mine)
        whole = sum(r["found"] == r["of"] for r in told)
        print(
            f"{form:8} status {good}/{len(mine)} | passages: all {whole}/{len(told)}"
            f" any {sum(r['found'] > 0 for r in told)}/{len(told)}"
            f" | p50 {statistics.median(seconds):.2f} s"
            f" p95 {statistics.quantiles(seconds, n=20)[-1]:.2f} s"
            f" | calls {statistics.mean(r.get('calls') or 0 for r in mine):.2f}"
            f" | INR {statistics.mean(r.get('inr') or 0 for r in mine):.3f}",
            dict(Counter(r["status"] for r in mine)),
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--forms", default=",".join(FORMS))
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--repeat", type=int, default=1)
    # For a controlled experiment: --set ai.retrieval.TOP_PASSAGES=7
    parser.add_argument("--raw", action="store_true", help="never write a question in English")
    parser.add_argument("--set", action="append", default=[])
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text("utf-8")) * args.repeat
    for change in args.set:
        name, value = change.split("=", 1)
        module, constant = name.rsplit(".", 1)
        target = importlib.import_module(f"serene_reads.{module}")
        assert hasattr(target, constant), name
        setattr(target, constant, json.loads(value))
    if args.raw:
        retrieval.is_english = lambda text: True
    watch()
    work = run(cases, args.forms.split(","), args.audio)
    rows = asyncio.run(work, loop_factory=asyncio.SelectorEventLoop)
    args.out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    summary(rows)


if __name__ == "__main__":
    main()
