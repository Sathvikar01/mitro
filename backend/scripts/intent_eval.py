"""Does a question reach the right source, and are the right saved words chosen? Raw events only.

    python -m scripts.intent_eval HISTORIES.json[,MORE.json] QUESTIONS.json OUT.json

No memory is made, so this is the harder case. Every decision is compared with the event ids that
the set names. No model judges here. Needs TEST_DATABASE_URL and SARVAM_API_KEY.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

import psycopg

from mitro.ai.answers import Question, answer_question
from mitro.config import Settings
from mitro.errors import ApiError
from mitro.reading import progress
from scripts import memory_lab as lab


async def run(histories: list[dict[str, Any]], sets: dict[str, Any]) -> list[dict[str, Any]]:
    server, results = os.environ["TEST_DATABASE_URL"], []
    for name in ("alice", "home"):
        cases = [h for h in histories if h["id"] in sets and h["book"] == name]
        database = f"lab_{uuid.uuid4().hex[:10]}"
        with psycopg.connect(server, autocommit=True) as conn:
            conn.execute(f'create database "{database}"')
        url = psycopg.conninfo.make_conninfo(server, dbname=database)
        # One case asks many questions, and the limits of one reader would refuse the last ones.
        settings = Settings(daily_call_limit=10_000, minute_call_limit=10_000)
        world = lab.LabWorld(url, settings, name)
        try:
            await world.open()
            asked = await asyncio.gather(*(ask_all(world, c, sets[c["id"]]) for c in cases))
            results += [row for rows in asked for row in rows]
        finally:
            await world.close()
            with psycopg.connect(server, autocommit=True) as conn:
                conn.execute(f'drop database "{database}" with (force)')
    return results


async def ask_all(world: Any, case: dict[str, Any], questions: list[Any]) -> list[dict[str, Any]]:
    reader, session = lab.Reader(world, case), uuid.uuid4()
    async with world.db.reader_tx(reader.reader) as conn:
        await progress.start_session(conn, reader.reader, world.book, session)
    for entry in (e for step in case["steps"] for e in step.get("session", [])):
        async with world.db.reader_tx(reader.reader) as conn:
            event_id = await reader.record(conn, reader.reader, session, entry)
        reader.keys[str(event_id)] = entry["key"]
    found = []
    for text, language, asks, gold, ok, selection in questions:
        await world.turn(1.5)
        spot = world.find(selection) if selection else None
        question = Question(
            text, language, "text", [spot] if spot else [], None, None, None, uuid.uuid4().hex
        )
        started = time.perf_counter()
        row = {
            "case": case["id"],
            "question": text,
            "language": language,
            "asks": asks,
            "gold": sorted(gold),
            "ok": sorted(ok),
        }
        try:
            answer = await answer_question(
                world.db, world.sarvam, reader.reader, world.book, question
            )
        except ApiError as error:
            found.append(row | {"status": error.code, "shown": [], "answer": ""})
            continue
        shown = sorted(str(reader.key_of(m)) for m in answer["memories"] if m.get("event_id"))
        found.append(
            row
            | {
                "status": answer["status"],
                "shown": shown,
                "answer": answer["answer"],
                "seconds": round(time.perf_counter() - started, 2),
                "calls": answer["attempts"],
                "cost": answer["cost_inr"],
            }
        )
    return found


def score(row: dict[str, Any]) -> str:
    if row["status"] not in ("answered", "from_memory", "not_in_text", "declined_spoiler"):
        return "failed"
    if row["asks"] == "book":
        return (
            "right"
            if not row["shown"] and row["status"] == "answered"
            else ("own words shown" if row["shown"] else "no book answer")
        )
    if row["asks"] == "mine" and row["status"] == "answered":
        return "book summary"
    if set(row["shown"]) - set(row["gold"]) - set(row["ok"]):
        return "wrong words"
    if not row["gold"]:
        return "right"
    if not set(row["shown"]) & set(row["gold"]):
        return "missed words"
    return "right" if row["asks"] == "mine" or row["status"] == "answered" else "no book answer"


def main() -> None:
    sets, out = Path(sys.argv[2]), Path(sys.argv[3])
    cases = [c for p in sys.argv[1].split(",") for c in json.loads(Path(p).read_text("utf-8"))]
    questions = json.loads(sets.read_text("utf-8"))["questions"]
    rows = asyncio.run(run(cases, questions), loop_factory=asyncio.SelectorEventLoop)
    for row in rows:
        row["score"] = score(row)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    print(dict(Counter(r["score"] for r in rows)))
    for kind in ("mine", "both", "book"):
        print(kind, dict(Counter(r["score"] for r in rows if r["asks"] == kind)))
    for r in rows:
        if r["score"] != "right":
            print(
                r["score"],
                "|",
                r["case"],
                r["question"],
                "| gold",
                r["gold"],
                "| shown",
                r["shown"],
                "|",
                r["status"],
            )


if __name__ == "__main__":
    main()
