"""The real API for web/e2e/briefing.mjs, with a fake Sarvam. It costs nothing and sends nothing.

The scenes are the saved ones of the last paid run (docs/reports/final-eval.json). For any other
place the fake model answers with nonsense, so the page shows what a refused scene looks like.
The answers about single passages are saved ones (evals/companion/situations.json).

  TEST_DATABASE_URL=… python tests/walk_server.py [port]
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import sys
import time
import uuid
from types import SimpleNamespace
from typing import Any

import httpx
import psycopg
import uvicorn
from conftest import KEY, ROOT, SUPABASE, FakeSarvam, Reader, make_token
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from mitro.ai.sarvam import SarvamClient
from mitro.config import Settings
from mitro.main import create_app

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8763
SAVED = json.loads((ROOT / "docs/reports/final-eval.json").read_text(encoding="utf-8"))["outputs"][
    "briefings"
]
ANSWERS = {
    side["quote"]: side["answers"]["opus"]
    for pair in json.loads(
        (ROOT / "backend/evals/companion/situations.json").read_text(encoding="utf-8")
    )
    for side in (pair["a"], pair["b"])
}
HOME = (ROOT / "demo-books/the-home-and-the-world.txt").read_bytes()
ALICE = (ROOT / "demo-books/alices-adventures-in-wonderland.epub").read_bytes()
# 24 seconds of silence as a true MP3 file: MPEG-2 layer III, 32 kbit/s, 24 kHz.
SILENCE = (bytes([0xFF, 0xF3, 0x44, 0xC0]) + bytes(92)) * 1000


class SavedSarvam(FakeSarvam):
    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v2/chat/completions" and not self.chat:
            self.chat = [saved_scene]
        response = super().__call__(request)
        if request.url.path == "/text-to-speech" and response.is_success:
            return httpx.Response(200, json={"audios": [base64.b64encode(SILENCE).decode()]})
        return response


def saved_scene(prompt: str) -> str:
    """A scene of the paid run whose quotations all stand in the passages of this prompt."""
    marked = re.findall(r"^Marked sentence: (.*)$", prompt, re.M)
    if marked:
        return "\n".join(f"{n} | saved | {ANSWERS.get(q, 0)}" for n, q in enumerate(marked, 1))
    passages = dict(re.findall(r'<passage ref="(P\d+)">\n(.*?)\n</passage>', prompt, re.S))
    for case in SAVED:
        parts = {p["kind"]: p for p in case["parts"]}
        lines = []
        for quote in parts["scene"]["evidence"]["quotes"]:
            ref = next((r for r, text in passages.items() if quote["quote"] in text), None)
            lines.append(f"{ref} | {quote['quote']}" if ref else None)
        if all(lines):
            scene, question = parts["scene"]["text"], parts["question"]["text"]
            names = "Dodo" if "Dodo" in scene else "Alice"
            cited = "\n".join(line for line in lines if line)
            return (
                f"SCENE:\n{scene}\nCITATIONS:\n{cited}\nQUESTION:\n{question}\nNAMES: {names}\nEND"
            )
    return "nothing useful"


def new_database() -> str:
    admin = os.environ["TEST_DATABASE_URL"]
    name = "mitro_walk"
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f"drop database if exists {name} with (force)")
        conn.execute(f"create database {name}")
    url = make_conninfo(admin, dbname=name)
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute((ROOT / "backend/tests/supabase_shim.sql").read_text(encoding="utf-8"))
        for script in sorted((ROOT / "supabase/migrations").glob("*.sql")):
            conn.execute(script.read_text(encoding="utf-8"))
    return url


async def main() -> None:
    url = new_database()
    sarvam = SavedSarvam()
    settings = Settings(
        _env_file=None,
        database_url=SecretStr(url),
        supabase_url=SUPABASE,
        sarvam_api_key=SecretStr("test"),
        minute_call_limit=300,  # Two whole books are imported in one minute.
    )
    app = create_app(settings)
    http = httpx.Client(base_url=f"http://127.0.0.1:{PORT}", timeout=60)

    def sql(query: str, *params: Any) -> None:
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(query, params)

    def account() -> Reader:
        reader = Reader(http, uuid.uuid4())  # type: ignore[arg-type]
        sql("insert into auth.users (id, email) values (%s, %s)", reader.id, f"{reader.id}@test")
        token = make_token(reader.id, exp=int(time.time()) + 36_000)
        reader.headers = {"authorization": f"Bearer {token}"}
        return reader

    def remember(reader: Reader, book: str, words: str, memory: str) -> None:
        statement = {"event_type": "REFLECTION_RECORDED", "text": words}
        body = {"statement": statement, "book_id": book, "idempotency_key": uuid.uuid4().hex}
        reader.ok("POST", "/statements", json=body)
        sarvam.chat = [f"ACTION: ADD\nKIND: semantic\nQUOTE E1: {words}\nMEMORY: {memory}\nEND"]
        reader.ok("POST", "/memories/consolidation")

    def seed(kind: str) -> dict[str, Any]:
        reader = account()
        reader.ok("GET", "/me")
        alice = reader.upload(ALICE, "alice.epub").json()["book"]["id"]
        lamp = home = None
        if kind == "returning":
            lamp = reader.import_story()
            reader.read_to(lamp, "torn letter")
            reader.read_to(alice, "I almost wish I hadn’t gone down that rabbit-hole")
            words = "I argue with myself like Alice does before a big meeting."
            remember(reader, alice, words, "Argues with themselves like Alice.")
        elif kind == "two-books":
            home = reader.upload(HOME, "home.txt").json()["book"]["id"]
            for book, line in (
                (home, "Who am I, that I should dare do such a thing?"),
                (alice, "because I’m not myself, you see"),
            ):
                reader.move(book, reader.read_to(book, line)["id"], "marked_read")
        elif kind == "kannada":
            reader.ok("PATCH", "/companion/settings", json={"answer_language": "kn"})
            reader.read_to(alice, "looking as solemn as she could")
        token = reader.headers["authorization"].split()[1]
        return {"id": str(reader.id), "token": token, "alice": alice, "lamp": lamp, "home": home}

    @app.post("/walk/account/{kind}")
    def make_account(kind: str) -> dict[str, Any]:
        return seed(kind)

    @app.post("/walk/days/{reader}/{days}")
    def days_pass(reader: uuid.UUID, days: int) -> None:
        for change in (
            "briefings set local_date = local_date - %s",
            "briefing_hides set local_date = local_date - %s",
            "reading_plans set local_date = local_date - %s",
            "briefing_scenes set claimed_at = claimed_at - make_interval(days => %s)",
            "reading_progress set updated_at = updated_at - make_interval(days => %s)",
        ):
            sql(f"update {change} where reader_id = %s", days, reader)

    @app.post("/walk/speech/{works}")
    def speech(works: bool) -> None:
        sarvam.fail.clear()
        if not works:
            sarvam.fail["/text-to-speech"] = httpx.Response(400, json={})

    @app.get("/walk/calls")
    def calls() -> dict[str, int]:
        return {
            "chat": len(sarvam.calls("/v2/chat/completions")),
            "speech": len(sarvam.calls("/text-to-speech")),
        }

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
    running = asyncio.create_task(server.serve())
    while not server.started and not running.done():
        await asyncio.sleep(0.1)
    fake = httpx.AsyncClient(transport=httpx.MockTransport(sarvam), base_url="https://sarvam.test")
    app.state.sarvam = SarvamClient(settings, fake)
    app.state.verifier.keys = SimpleNamespace(
        get_signing_key_from_jwt=lambda _: SimpleNamespace(key=KEY.public_key())
    )
    print("ready", flush=True)
    await running


if __name__ == "__main__":
    if sys.platform == "win32":  # psycopg cannot use the default loop of Windows.
        asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(main())
