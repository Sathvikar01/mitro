"""One reader, two books, five visits: does Mitro know them better after each one? Live Sarvam.

    TEST_DATABASE_URL=... SARVAM_API_KEY=... python -m scripts.living_demo out.json

It costs about INR 3 and takes one to two minutes. It uses the real API over a new local database.
Between two visits, everything that is stored becomes six days older. The reader never asks Mitro to
remember, compare or recall anything. `checks` in the result says what was expected and what came.
"""

from __future__ import annotations

import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import psycopg
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from pydantic import SecretStr

from mitro.ai.sarvam import SarvamClient
from mitro.config import ROOT, Settings
from mitro.ingestion import build_book, parse_file
from mitro.main import create_app

ALICE, HOME = "alices-adventures-in-wonderland.epub", "the-home-and-the-world.txt"
READ = {ALICE: 545, HOME: 125}  # The last passage that gets a vector.
KEY = "Alice wants to get through that little door into the garden. I wonder if she ever will."
SELF = "Once her size changes, Alice no longer knows who she is. She has lost her sense of self."
AGAIN = (
    "She cannot even tell the Caterpillar who she is. Each change takes a piece of her self away."
)
DANGER = "The Queen is truly dangerous. She will really have somebody killed."
HARMLESS = "The Queen is not dangerous at all. It is only noise, nobody is ever really killed."
BIMALA = (
    "Bimala no longer knows who she is, now that the outside world came in. Her old self is gone."
)
PRIVATE = "Alice reminds me of my own sister Tara, who also got lost."


class Demo:
    def __init__(self, url: str, settings: Settings) -> None:
        self.url, self.settings, self.reader = url, settings, uuid.uuid4()
        self.books: dict[str, UUID] = {}
        self.ids: dict[tuple[str, int], str] = {}
        self.story: list[dict[str, Any]] = []
        self.checks: list[dict[str, Any]] = []

    def sql(self, query: Any, *params: Any) -> list[dict[str, Any]]:
        with psycopg.connect(self.url, autocommit=True, row_factory=dict_row) as conn:
            cursor = conn.execute(query, params or None)
            return cursor.fetchall() if cursor.description else []

    def fill(self, cache: Path) -> None:
        """The tables, the two books with their vectors, and one reader."""
        scripts = [ROOT / "backend/tests/supabase_shim.sql"]
        for script in [*scripts, *sorted((ROOT / "supabase/migrations").glob("*.sql"))]:
            self.sql(script.read_text(encoding="utf-8"))
        for name, last in READ.items():
            data = (ROOT / "demo-books" / name).read_bytes()
            parsed, kind = parse_file(data, name)
            built = build_book(parsed, kind, data, owner_id=None)
            self.books[name] = built.book["id"]
            vectors = self.vectors(
                cache / f"{name}.json", [p["content"] for p in built.passages[:last]]
            )
            with psycopg.connect(self.url, autocommit=True) as conn, conn.cursor() as cursor:
                rows = (
                    ("books", [built.book]),
                    ("chapters", built.chapters),
                    ("passages", built.passages),
                )
                for table, values in rows:
                    names = list(values[0])
                    marks = ", ".join(["%s"] * len(names))
                    cursor.executemany(
                        f"insert into {table} ({', '.join(names)}) values ({marks})",
                        [[row[n] for n in names] for row in values],
                    )
                cursor.executemany(
                    "update passages set embedding = %s::extensions.vector where id = %s",
                    [
                        (json.dumps(v), p["id"])
                        for v, p in zip(vectors, built.passages, strict=False)
                    ],
                )
            self.ids |= {(name, p["seq"]): str(p["id"]) for p in built.passages}
        self.sql("insert into auth.users (id, email) values (%s, 'e@test')", self.reader)
        self.sql("update profiles set is_synthetic = true where id = %s", self.reader)

    def vectors(self, saved: Path, texts: list[str]) -> list[list[float]]:
        """The vectors of the book are the same in each run, so they are paid for once."""
        if saved.exists():
            return json.loads(saved.read_text())
        found: list[list[float]] = []
        key = self.settings.sarvam_api_key.get_secret_value()
        with httpx.Client(base_url=self.settings.sarvam_base_url, timeout=60) as http:
            for i in range(0, len(texts), 40):
                body = {
                    "model": self.settings.embedding_model,
                    "input": [f"title: none | text: {t}" for t in texts[i : i + 40]],
                }
                reply = http.post(
                    "/v2/embeddings", json=body, headers={"api-subscription-key": key}
                ).raise_for_status()
                found += [row["embedding"] for row in reply.json()["data"]]
        saved.write_text(json.dumps(found))
        return found

    def later(self, days: int = 6) -> None:
        """Everything that is stored becomes older. The triggers wait."""
        columns = self.sql(
            "select c.table_name as t, c.column_name as c from information_schema.columns c"
            " join information_schema.tables b using (table_schema, table_name)"
            " where table_schema = 'public' and b.table_type = 'BASE TABLE'"
            " and c.data_type = 'timestamp with time zone' and is_generated = 'NEVER'"
        )
        with psycopg.connect(self.url) as conn:
            conn.execute("set session_replication_role = replica")
            for table in {row["t"] for row in columns}:
                moves = ", ".join(
                    f"{r['c']} = {r['c']} - interval '{days} days'"
                    for r in columns
                    if r["t"] == table
                )
                conn.execute(f"update public.{table} set {moves}")

    def call(self, method: str, path: str, **rest: Any) -> Any:
        started = time.perf_counter()
        reply = self.http.request(method, f"/api/v1{path}", **rest)
        if reply.status_code >= 400:
            raise SystemExit(f"{method} {path}: {reply.status_code} {reply.text[:300]}")
        self.seconds = round(time.perf_counter() - started, 2)
        return reply.json() if reply.content else None

    def open(self, book: str, **rest: Any) -> str:
        session = str(uuid.uuid4())
        self.call(
            "POST", f"/books/{self.books[book]}/sessions", json={"session_id": session, **rest}
        )
        return session

    def go(self, book: str, session: str, seq: int) -> dict[str, Any] | None:
        """Read on to a place, and what Mitro brings back there by itself."""
        self.call("PUT", f"/books/{self.books[book]}/progress", json={
            "passage_id": self.ids[book, seq], "movement": "marked_read", "session_id": session,
            "idempotency_key": uuid.uuid4().hex})  # fmt: skip
        body = {"seq": seq, "session_id": session}
        moment = self.call("POST", f"/books/{self.books[book]}/moments", json=body)["moment"]
        self.story.append({"at": seq, "book": book, "moment": moment, "seconds": self.seconds})
        return moment

    def say(self, book: str, session: str, seq: int, text: str) -> None:
        self.call("POST", "/statements", json={
            "statement": {"event_type": "REFLECTION_RECORDED", "text": text},
            "book_id": str(self.books[book]), "passage_id": self.ids[book, seq],
            "session_id": session, "idempotency_key": uuid.uuid4().hex})  # fmt: skip
        self.story.append({"at": seq, "book": book, "reader": text})

    def end(self, session: str) -> None:
        self.call("POST", f"/sessions/{session}/end")

    def check(self, name: str, passed: Any, detail: Any = None) -> None:
        self.checks.append({"check": name, "passed": bool(passed), "detail": detail})
        print("PASS" if passed else "FAIL", name, "" if detail is None else f"| {detail}")

    def run(self) -> None:
        # Visit 1, Alice, chapters 1 and 2.
        one = self.open(ALICE)
        quiet = [self.go(ALICE, one, 25)]
        self.say(ALICE, one, 25, KEY)
        quiet.append(self.go(ALICE, one, 45))
        self.say(ALICE, one, 45, SELF)
        self.end(one)
        self.later()

        # Visit 2, to the Caterpillar. The reader only closes the laptop: no end, no request.
        two = self.open(ALICE)
        quiet.append(self.go(ALICE, two, 110))
        self.go(ALICE, two, 158)
        self.say(ALICE, two, 158, AGAIN)
        self.later(1)
        tick = self.http.post("/api/v1/companion/tick", headers={"authorization": "Bearer cron"})
        self.story.append({"while_away": tick.json()})
        found = self.sql(
            "select text from memories where reader_id = %s and status = 'active'", self.reader
        )
        self.check(
            "dreams alone after a visit without an end", tick.json().get("dreams"), tick.json()
        )
        self.check("keeps the words of that visit", len(found) >= 2, [r["text"] for r in found])
        self.later(5)

        # A visit without memory.
        off = self.open(ALICE, without_memory=True)
        self.say(ALICE, off, 158, PRIVATE)
        self.end(off)

        # Visit 3, to the garden, then the Queen.
        three = self.open(ALICE)
        quiet.append(self.go(ALICE, three, 300))
        garden = self.go(ALICE, three, 416)
        self.check(
            "brings the garden back at the door",
            garden and "garden" in garden["page"]["words"],
            garden,
        )
        self.go(ALICE, three, 460)
        self.say(ALICE, three, 460, DANGER)
        self.end(three)
        self.later()

        # Visit 4, the Gryphon says that nobody is executed.
        four = self.open(ALICE)
        queen = self.go(ALICE, four, 537)
        self.check(
            "remembers the view of the Queen", queen and queen["page"]["words"] == DANGER, queen
        )
        self.say(ALICE, four, 537, HARMLESS)
        self.end(four)
        self.later()

        # Visit 5, another book.
        five = self.open(HOME)
        self.go(HOME, five, 112)
        self.say(HOME, five, 112, BIMALA)
        self.end(five)
        self.later(1)

        insights = self.call("GET", "/insights")
        self.story.append({"insights": insights})
        threads = [i for i in insights if i["kind"] == "thread"]
        words = [[p["words"] for p in i["pages"]] for i in threads]
        # The later words can also become a new version of the same memory. It then holds both.
        held = self.sql(
            "select m.text from memories m where m.reader_id = %s and m.status = 'active' and 2 ="
            " (select count(*) from reader_events e where e.event_id = any(m.event_ids)"
            " and e.payload ->> 'text' in (%s, %s))", self.reader, SELF, AGAIN,
        )  # fmt: skip
        self.check(
            "joins two visits of one book", held or any(SELF in w and AGAIN in w for w in words),
            {"threads": words, "one_memory": [r["text"] for r in held]},
        )  # fmt: skip
        self.check(
            "links two books", any(i["across_books"] for i in threads),
            [i["reason"] for i in threads if i["across_books"]],
        )  # fmt: skip
        active = self.sql("select text from memories where reader_id = %s and status = 'active'"
                          " and text ilike '%%queen%%'", self.reader)  # fmt: skip
        changed = any(
            i["kind"] == "change" and i["pages"][-1]["words"] == HARMLESS for i in insights
        )
        self.check(
            "knows that the view changed", changed or len(active) == 1, [r["text"] for r in active]
        )
        answer = self.call("POST", f"/books/{self.books[ALICE]}/questions", json={
            "question": "Is the Queen of Hearts really dangerous?", "answer_language": "en",
            "idempotency_key": uuid.uuid4().hex})  # fmt: skip
        self.story.append({"answer": answer["answer"], "memories": answer["memories"]})
        notes = str([m.get("note") for m in answer["memories"]])
        shown = json.dumps(answer["memories"], default=str)
        self.check("an answer gives the present view, not the old one",
                   HARMLESS in notes and DANGER not in notes,
                   shown)  # fmt: skip
        self.check(
            "stays quiet where nothing belongs", not any(quiet), [q and q["quote"] for q in quiet]
        )
        kept = self.sql(
            "select text from memories where reader_id = %s and text ilike '%%Tara%%'", self.reader
        )
        self.check(
            "never keeps a visit without memory", not kept and "Tara" not in json.dumps(insights)
        )


def main(out: str) -> None:
    admin, name = os.environ["TEST_DATABASE_URL"], f"living_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f'create database "{name}"')
    url = psycopg.conninfo.make_conninfo(admin, dbname=name)
    settings = Settings(database_url=SecretStr(url),
        supabase_url="https://none.invalid", cron_secret=SecretStr("cron"),
                        telegram_bot_token=SecretStr(""), minute_call_limit=1000,
                        daily_spend_limit_inr=6)  # fmt: skip
    replies: list[dict[str, str]] = []
    chat = SarvamClient.chat

    async def recorded(self: SarvamClient, messages: Any, log: Any, **more: Any) -> str:
        reply = await chat(self, messages, log, **more)
        replies.append({"prompt": more["prompt_version"], "reply": reply})
        return reply

    SarvamClient.chat = recorded  # type: ignore[method-assign]
    demo = Demo(url, settings)
    demo.fill(Path(out).resolve().parent)
    app = create_app(settings)

    class Verifier:
        def verify(self, token: str) -> UUID:
            return UUID(token)

    started = time.perf_counter()
    with TestClient(app) as client:
        app.state.verifier = Verifier()
        client.headers["authorization"] = f"Bearer {demo.reader}"
        demo.http = client
        try:
            demo.run()
        finally:
            cost = demo.sql("select prompt_version, count(*)::int as calls,"
                            " sum(cost_inr)::float as inr,"
                            " count(*) filter (where status <> 'ok')::int as failed"
                            " from model_calls group by 1 order by 1")  # fmt: skip
            result = {"checks": demo.checks, "story": demo.story, "cost": cost, "replies": replies,
                      "seconds": round(time.perf_counter() - started, 1)}  # fmt: skip
            Path(out).write_text(
                json.dumps(result, indent=1, ensure_ascii=False, default=str), "utf-8"
            )
            print(f"INR {sum(c['inr'] or 0 for c in cost):.2f}, {result['seconds']} s")


if __name__ == "__main__":
    main(sys.argv[1])
