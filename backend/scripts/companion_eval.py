"""Companion evaluation: live Sarvam, a local PostgreSQL, scripted readers. It costs about INR 15.

    python -m scripts.companion_eval dev out.json       # development cases
    python -m scripts.companion_eval questions out.json # development questions in three languages
    python -m scripts.companion_eval final out.json     # the frozen cases: measure, do not tune
    python -m scripts.companion_eval dev out.json quiet # no speech, for a cheap repeat

It needs TEST_DATABASE_URL (a server where it may create a database) and SARVAM_API_KEY. The script
runs the code of the product. It does not judge: it writes each output next to its sources, and
someone else reads them. Vectors of the two books are kept in the temp folder.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import statistics
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg

from mitro import events
from mitro.ai.answers import Question, Selection, answer_question
from mitro.ai.sarvam import CallLog, SarvamClient
from mitro.companion import briefing, connections
from mitro.config import ROOT, Settings
from mitro.db import Database
from mitro.errors import ApiError
from mitro.ingestion import build_book, parse_file
from mitro.memory.dream import consolidate
from mitro.reading import highlights
from scripts.memory_eval import PACE, utf16_length

BOOKS = {
    "alice": "alices-adventures-in-wonderland.epub",
    "home": "the-home-and-the-world.txt",
}
AT_ONCE = 6
VECTORS = Path(tempfile.gettempdir()) / "mitro-eval-vectors.json"
SAME = str.maketrans("“”‘’", "\"\"''")


def load(name: str) -> dict[str, list[dict[str, Any]]]:
    if name == "questions":
        file = ROOT / "backend/evals/companion/questions.json"
        questions = json.loads(file.read_text(encoding="utf-8"))
        return {
            "briefings": [], "kannada_questions": questions, "spoilers": [], "connections": []
        }  # fmt: skip
    if name == "dev":
        return json.loads((ROOT / "backend/evals/companion/dev.json").read_text(encoding="utf-8"))
    if name != "final":  # A typing mistake must not run the frozen cases.
        raise SystemExit(__doc__)
    folder = ROOT / "backend/evals/final"
    data = (folder / "final.json").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != (folder / "FROZEN.sha256").read_text().split()[0]:
        raise SystemExit("final.json changed after it was frozen.")
    return json.loads(data)


class World:
    def __init__(self, url: str) -> None:
        self.url = url
        self.db = Database(url)
        self.sarvam = SarvamClient(Settings(daily_call_limit=10_000, minute_call_limit=10_000))
        self.passages: dict[str, list[dict[str, Any]]] = {}
        self.next_call = 0.0

    async def turn(self) -> None:
        """Wait for a free place under the provider's limit. This wait is not part of a latency."""
        at = max(self.next_call, time.perf_counter())
        self.next_call = at + PACE
        await asyncio.sleep(at - time.perf_counter())

    def find(self, book: str, words: str) -> dict[str, Any]:
        wanted = words.translate(SAME)
        for passage in self.passages[book]:
            if wanted in passage["content"].translate(SAME):
                return passage
        raise SystemExit(f"These words are not in {book}: {words!r}")

    def select(self, book: str, words: str) -> Selection:
        passage = self.find(book, words)
        start = passage["content"].translate(SAME).find(words.translate(SAME))
        before = utf16_length(passage["content"][:start])
        return Selection(passage["id"], before, before + utf16_length(words))

    async def open(self, reach: dict[str, list[str]]) -> None:
        """Both books, with vectors up to the last place that a case has read."""
        known: dict[str, list[float]] = (
            json.loads(VECTORS.read_text(encoding="utf-8")) if VECTORS.exists() else {}
        )
        with psycopg.connect(self.url, autocommit=True) as conn, conn.cursor() as cursor:
            conn.execute((ROOT / "backend/tests/supabase_shim.sql").read_text(encoding="utf-8"))
            for script in sorted((ROOT / "supabase/migrations").glob("*.sql")):
                conn.execute(script.read_text(encoding="utf-8"))
            for name, file in BOOKS.items():
                data = (ROOT / "demo-books" / file).read_bytes()
                parsed, file_format = parse_file(data, file)
                built = build_book(parsed, file_format, data, owner_id=None)
                self.passages[name] = built.passages
                for table, rows in (
                    ("books", [built.book]), ("chapters", built.chapters),
                    ("passages", built.passages),
                ):  # fmt: skip
                    names = list(rows[0])
                    marks = ", ".join(["%s"] * len(names))
                    cursor.executemany(
                        f"insert into {table} ({', '.join(names)}) values ({marks})",
                        [[row[n] for n in names] for row in rows],
                    )
                last = max((self.find(name, w)["seq"] for w in reach[name]), default=0)
                read = [p for p in built.passages if p["seq"] <= last]
                new = [p for p in read if p["content"] not in known]
                for i in range(0, len(new), 40):
                    group = new[i : i + 40]
                    texts = [f"title: none | text: {p['content']}" for p in group]
                    vectors = await self.sarvam.embed(texts, CallLog())
                    known |= {p["content"]: v for p, v in zip(group, vectors, strict=True)}
                cursor.executemany(
                    "update passages set embedding = %s::extensions.vector where id = %s",
                    [(json.dumps(known[p["content"]]), p["id"]) for p in read],
                )
        VECTORS.write_text(json.dumps(known), encoding="utf-8")
        await self.db.pool.open()

    def new_reader(self, language: str, places: dict[str, str]) -> UUID:
        reader = uuid.uuid4()
        with psycopg.connect(self.url, autocommit=True) as conn:
            conn.execute("insert into auth.users (id, email) values (%s, %s)", (reader, "e@test"))
            conn.execute(
                "update profiles set is_synthetic = true, answer_language = %s where id = %s",
                (language, reader),
            )
            for book, words in places.items():
                place = self.find(book, words)
                conn.execute(
                    "insert into reading_progress (reader_id, book_id, current_passage_id,"
                    " current_seq, furthest_seq) values (%s, %s, %s, %s, %s)",
                    (reader, place["book_id"], place["id"], place["seq"], place["seq"]),
                )
        return reader

    async def live(self, reader: UUID, entries: list[dict[str, Any]], book: str | None) -> None:
        """The events of one finished session for each book, then the real consolidation."""
        sessions: dict[str, UUID] = {}
        for entry in entries:
            name, kind, text = entry.get("book") or book, entry["type"], entry["text"]
            assert name is not None
            spot = self.select(name, entry["at"]) if entry["at"] else None
            book_id = self.passages[name][0]["book_id"]
            async with self.db.reader_tx(reader) as conn:
                if name not in sessions:
                    sessions[name] = uuid.uuid4()
                    await conn.execute(
                        "insert into reading_sessions (id, reader_id, book_id, start_seq, end_seq)"
                        " values (%s, %s, %s, 1, 1)",
                        (sessions[name], reader, book_id),
                    )
                if spot and kind in ("note", "highlight"):
                    await highlights.create_highlight(
                        conn, reader, book_id, highlight_id=uuid.uuid4(),
                        passage_id=spot.passage_id, start=spot.start_offset, end=spot.end_offset,
                        note=text if kind == "note" else None, session_id=sessions[name],
                    )  # fmt: skip
                    continue
                payload: Any
                if kind == "reflection":
                    payload = events.ReflectionRecorded(text=text)
                elif kind == "preference":
                    payload = events.PreferenceStated(preference="in_own_words", value=text)
                else:
                    payload = events.QuestionAsked(
                        question=text, answer_language="en", input_mode="text", preset=None,
                        selection=entry["at"], furthest_seq=1,
                    )  # fmt: skip
                await events.record(
                    conn, reader, payload, f"eval:{uuid.uuid4()}", book_id=book_id,
                    passage_id=spot.passage_id if spot else None, session_id=sessions[name],
                )  # fmt: skip
        with psycopg.connect(self.url, autocommit=True) as conn:
            conn.execute(
                "update reading_sessions set ended_at = now(), end_reason = 'closed'"
                " where reader_id = %s",
                (reader,),
            )
        if entries:
            await self.turn()
            await consolidate(self.db, self.sarvam, reader)

    def look(self, reader: UUID) -> dict[str, Any]:
        with psycopg.connect(self.url) as conn:
            memories = conn.execute(
                "select text from memories where reader_id = %s and status = 'active'", (reader,)
            ).fetchall()
            calls = conn.execute(
                "select service, prompt_version, status, latency_ms, input_tokens, output_tokens,"
                " cost_inr::float, attempt from model_calls where reader_id = %s"
                " order by created_at", (reader,),
            ).fetchall()  # fmt: skip
        return {"memories": [m[0] for m in memories], "calls": [list(c) for c in calls]}


async def brief(world: World, case: dict[str, Any], speak: bool) -> dict[str, Any]:
    reader = world.new_reader(case["language"], {case["book"]: case["stopped_at"]})
    await world.live(reader, case["events"], case["book"])
    await world.turn()
    started = time.perf_counter()
    made = await briefing.make_briefing(world.db, world.sarvam, reader)
    seconds = time.perf_counter() - started
    result = {"parts": made["parts"], "seconds": round(seconds, 2)}
    if speak:
        started = time.perf_counter()
        audio = await briefing.speak_briefing(world.db, world.sarvam, reader, made["id"])
        result |= {
            "speech_seconds": round(time.perf_counter() - started, 2),
            "audio_seconds": briefing.mp3_seconds(audio),
            "characters": len(briefing.spoken_text(made["parts"])),
        }
    return result | world.look(reader)


async def ask(world: World, case: dict[str, Any]) -> dict[str, Any]:
    language = case.get("language", "kn")
    reader = world.new_reader(language, {case["book"]: case["read_to"]})
    chosen = case.get("selection")
    question = Question(
        text=case["question"], answer_language=language, input_mode="text",
        selections=[world.select(case["book"], chosen)] if chosen else [], preset=None,
        transcript_event_id=None, session_id=None, key=uuid.uuid4().hex,
    )  # fmt: skip
    await world.turn()
    started = time.perf_counter()
    book_id = world.passages[case["book"]][0]["book_id"]
    try:
        answer = await answer_question(world.db, world.sarvam, reader, book_id, question)
    except ApiError as error:
        answer = {"status": f"failed: {error.code}", "answer": "", "citations": [], "attempts": 0}
    return {
        "status": answer["status"],
        "answer": answer["answer"],
        "quotes": [c["quote"] for c in answer["citations"]],
        "attempts": answer["attempts"],
        "seconds": round(time.perf_counter() - started, 2),
    } | world.look(reader)


async def connect(world: World, case: dict[str, Any]) -> dict[str, Any]:
    places = {"alice": case["alice_read_to"], "home": case["home_read_to"]}
    reader = world.new_reader("en", places)
    await world.live(reader, case["events"], None)
    await world.turn()
    started = time.perf_counter()
    outcome = await connections.refresh(world.db, world.sarvam, reader)
    seconds = time.perf_counter() - started
    async with world.db.reader_tx(reader) as conn:
        found = await connections.list_connections(conn, reader)
    return {"outcome": outcome, "found": found, "seconds": round(seconds, 2)} | world.look(reader)


async def main(name: str, out: Path, speak: bool) -> None:
    cases = load(name)
    reach: dict[str, list[str]] = {"alice": [], "home": []}
    for case in cases["briefings"]:
        reach[case["book"]].append(case["stopped_at"])
    for case in cases["kannada_questions"] + cases["spoilers"]:
        reach[case["book"]].append(case["read_to"])
    for case in cases["connections"]:
        for book, places in reach.items():
            places.append(case[f"{book}_read_to"])
    server, database = os.environ["TEST_DATABASE_URL"], f"eval_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(server, autocommit=True) as conn:
        conn.execute(f'create database "{database}"')
    world = World(psycopg.conninfo.make_conninfo(server, dbname=database))
    results: dict[str, list[dict[str, Any]]] = {}
    try:
        await world.open(reach)
        free = asyncio.Semaphore(AT_ONCE)

        async def one(kind: str, case: dict[str, Any]) -> dict[str, Any]:
            async with free:
                if kind == "briefings":
                    result = await brief(world, case, speak)
                elif kind == "connections":
                    result = await connect(world, case)
                else:
                    result = await ask(world, case)
                return {"case": case, "result": result}

        for kind, some in cases.items():
            results[kind] = await asyncio.gather(*(one(kind, case) for case in some))
    finally:
        await world.db.pool.close()
        await world.sarvam.close()
        with psycopg.connect(server, autocommit=True) as conn:
            conn.execute(f'drop database "{database}" with (force)')
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    calls = [c for rows in results.values() for r in rows for c in r["result"]["calls"]]
    print("INR", round(sum(c[6] or 0 for c in calls), 2), "calls", len(calls))
    print("failed calls", sum(c[2] != "ok" for c in calls), "retries", sum(c[7] > 1 for c in calls))
    for kind, rows in results.items():
        if not rows:
            continue
        times = [r["result"]["seconds"] for r in rows]
        print(kind, len(rows), "median s", statistics.median(times), "max s", max(times))


if __name__ == "__main__":
    # psycopg cannot use the default event loop of Windows.
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    speech = sys.argv[3:] != ["quiet"]
    asyncio.run(main(sys.argv[1], Path(sys.argv[2]), speech), loop_factory=factory)
