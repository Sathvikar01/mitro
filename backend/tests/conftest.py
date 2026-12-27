from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from pydantic import SecretStr

from mitro.ai.prompts import MEMORY_ANSWER_PROMPT, NOTE_CHECK_PROMPT, OWN_WORDS_PROMPT, load
from mitro.ai.sarvam import CallLog, SarvamClient
from mitro.config import Settings
from mitro.ingestion import build_book, parse_file
from mitro.main import create_app
from mitro.memory import recall

ROOT = Path(__file__).resolve().parents[2]
SUPABASE = "https://test.supabase.co"
KEY = ec.generate_private_key(ec.SECP256R1())

STORY = """Title: The Lamp of Hampi
Author: Test Author
Language: English

CHAPTER ONE

Meera carried a brass lamp to the old temple because the evening power cut had made the steps dark.

"Who lit this lamp before me?" she asked, but only the parrot on the wall answered her.

CHAPTER TWO

In the morning Meera found a torn letter under the lamp. It was written in green ink.

The letter asked her to bring three mangoes to the river gate before noon.

CHAPTER THREE

At the river gate the ferryman Basava confessed that he had written the letter himself.

He was her grandfather, and he had come home after twenty years at sea.
"""


# Each test process loads the app and has its own PostgreSQL database. GitHub runs 4 of them. A
# laptop with more cores has other work too: one process for each core used up its memory.
MAX_AUTO_WORKERS = 4


def pytest_xdist_auto_num_workers(config: pytest.Config) -> int | None:
    """The number of test processes of `-n auto`. PYTEST_XDIST_AUTO_NUM_WORKERS still wins."""
    if os.environ.get("PYTEST_XDIST_AUTO_NUM_WORKERS"):
        return None
    return min(os.cpu_count() or 1, MAX_AUTO_WORKERS)


def _add_time_zones(target: Path) -> None:
    """The PostgreSQL of pgserver comes without them. Supabase has them."""
    if target.exists():
        return
    import tzdata

    ready = target.with_name(f"timezone-{os.getpid()}")
    shutil.copytree(Path(tzdata.__file__).parent / "zoneinfo", ready)
    try:
        ready.rename(target)
    except OSError:  # Another test process was first.
        shutil.rmtree(ready)


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """One PostgreSQL server for the run, one database for each test process."""
    admin = os.environ.get("TEST_DATABASE_URL")
    if not admin:
        import pgserver

        _add_time_zones(Path(pgserver.__file__).parent / "pginstall/share/postgresql/timezone")
        # Not in the temp folder: a cleaner that deletes empty folders there breaks the server.
        data = Path.home() / ".cache" / "mitro-pg"
        data.mkdir(parents=True, exist_ok=True)  # Parallel test processes start together.
        admin = pgserver.get_server(data, cleanup_mode="stop").get_uri()
        with psycopg.connect(admin, autocommit=True) as conn:
            # The data is thrown away after the run, so nothing has to reach the disk in time.
            for setting in ("fsync", "synchronous_commit", "full_page_writes"):
                conn.execute(f"alter system set {setting} = off")
            conn.execute("select pg_reload_conf()")
    scripts = [ROOT / "backend/tests/supabase_shim.sql"]
    scripts += sorted((ROOT / "supabase/migrations").glob("*.sql"))
    texts = [script.read_text(encoding="utf-8") for script in scripts]
    version = hashlib.sha256("".join(texts).encode()).hexdigest()[:12]
    with psycopg.connect(admin, autocommit=True) as conn:
        # A database is used by one process at a time, and again by a later run: to create one
        # takes up to 20 seconds on Windows. The lock is free again when this connection closes.
        number = next(
            n for n in range(64)
            if conn.execute("select pg_try_advisory_lock(7, %s)", (n,)).fetchone() == (True,)
        )  # fmt: skip
        name = f"reads_{version}_{number}"
        url = psycopg.conninfo.make_conninfo(admin, dbname=name)
        found = conn.execute("select 1 from pg_database where datname = %s", (name,))
        if found.fetchone() is None:
            build = f"build_{uuid.uuid4().hex[:10]}"
            conn.execute(f'create database "{build}"')
            # Roles belong to the whole server, so only one process at a time may create them.
            conn.execute("select pg_advisory_lock(1)")
            with psycopg.connect(
                psycopg.conninfo.make_conninfo(admin, dbname=build), autocommit=True
            ) as own:
                for text in texts:
                    own.execute(text)
            conn.execute("select pg_advisory_unlock(1)")
            conn.execute(f'alter database "{build}" rename to "{name}"')
        with psycopg.connect(url, autocommit=True) as own:
            own.execute("delete from auth.users")
            own.execute("delete from public.books")
            own.execute("delete from public.model_calls")
        yield url


@pytest.fixture
def sql(database_url: str) -> Iterator[Callable[..., list[dict[str, Any]]]]:
    """Run SQL as the database owner, to look behind the API."""
    with psycopg.connect(database_url, autocommit=True, row_factory=dict_row) as conn:

        def run(query: str, *params: Any) -> list[dict[str, Any]]:
            cursor = conn.execute(query, params)
            return cursor.fetchall() if cursor.description else []

        yield run


# How the router reads "What did I say about the lamp?", and the same with a part about the book.
MINE_REPLY = "QUESTION: What did I say about the lamp?\nTHING: the lamp\nWHICH: all"
BOTH_REPLY = f"QUESTION: Why was it dark?\n{MINE_REPLY}"
BOOK_REPLY = "QUESTION: Why was it dark?"


class FakeSarvam:
    """Answers like Sarvam over HTTP. `chat` holds the replies to give, in order."""

    def __init__(self) -> None:
        self.chat: list[str | httpx.Response | Callable[[str], str]] = []
        # The refs of the notes that the answer call finds fitting. A reply in `chat` can also have
        # its own NOTES part. `check` is the reply of the second look; None says YES to each note.
        self.pick = ""
        self.check: str | httpx.Response | None = None
        # The reply of the router for questions about the reader. None: `mine`, YES to each note.
        self.own: str | httpx.Response | None = None
        self.fail: dict[str, httpx.Response | Exception] = {}
        self.transcript = "ಮೀರಾ ದೀಪವನ್ನು ಏಕೆ ತಂದಳು?"
        self.transcript_language = "kn-IN"
        self.english = "Why did Meera bring the lamp?"
        self.requests: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        is_json = request.headers["content-type"].startswith("application/json")
        body = json.loads(request.content) if is_json else {"raw": request.content}
        self.requests.append((path, body))
        failure = self.fail.get(path)
        if isinstance(failure, Exception):
            raise failure
        if failure is not None:
            return failure
        if path == "/v2/chat/completions":
            if _is(body, NOTE_CHECK_PROMPT):
                shown = re.findall(r'<note ref="(M\d+)"', body["messages"][1]["content"])
                verdicts = "\n".join(f"{ref} | a lamp | YES" for ref in shown)
                reply = verdicts if self.check is None else self.check
            elif _is(body, OWN_WORDS_PROMPT):
                shown = re.findall(r'<note ref="(M\d+)"', body["messages"][1]["content"])
                verdicts = "\n".join([MINE_REPLY, *(f"{ref} | a lamp | YES" for ref in shown)])
                reply = verdicts if self.own is None else self.own
            else:
                reply = self.chat.pop(0)
            if isinstance(reply, httpx.Response):
                return reply
            if callable(reply):
                reply = reply(body["messages"][1]["content"])
            if _is(body, MEMORY_ANSWER_PROMPT) and "NOTES:" not in reply:
                refs = "\n".join(f"{ref} | a | b | YES" for ref in self.pick.split())
                reply = re.sub(r"\n?END\s*$", f"\nNOTES:\n{refs}\nEND", reply)
            usage = {"prompt_tokens": 1000, "completion_tokens": 200}
            return httpx.Response(
                200, json={"choices": [{"message": {"content": reply}}], "usage": usage}
            )
        if path == "/speech-to-text":
            return httpx.Response(
                200,
                json={
                    "transcript": self.transcript,
                    "language_code": self.transcript_language,
                    "language_probability": 0.97,
                },
            )
        if path == "/text-to-speech":
            return httpx.Response(200, json={"audios": [base64.b64encode(b"ID3audio").decode()]})
        if path == "/translate":
            return httpx.Response(200, json={"translated_text": self.english})
        if path == "/v2/embeddings":
            data = [{"index": i, "embedding": _vector(t)} for i, t in enumerate(body["input"])]
            return httpx.Response(200, json={"data": data, "usage": {"total_tokens": 10}})
        raise AssertionError(path)

    def calls(self, path: str) -> list[dict[str, Any]]:
        return [body for called, body in self.requests if called == path]

    @property
    def prompts(self) -> list[str]:
        calls = self.calls("/v2/chat/completions")
        others = (NOTE_CHECK_PROMPT, OWN_WORDS_PROMPT)
        return [c["messages"][1]["content"] for c in calls if not any(_is(c, p) for p in others)]

    @property
    def checks(self) -> list[str]:
        calls = self.calls("/v2/chat/completions")
        return [c["messages"][1]["content"] for c in calls if _is(c, NOTE_CHECK_PROMPT)]

    @property
    def routed(self) -> list[str]:
        calls = self.calls("/v2/chat/completions")
        return [c["messages"][1]["content"] for c in calls if _is(c, OWN_WORDS_PROMPT)]


def _is(body: dict[str, Any], prompt: str) -> bool:
    # The first lines of a prompt have no field to fill in.
    return bool(body["messages"][0]["content"].startswith(load(prompt)[:150]))


@pytest.fixture(autouse=True)
def no_similarity_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """The limit belongs to the real vectors. Those below say nothing about the meaning."""
    monkeypatch.setattr(recall, "MIN_SIMILARITY", -1.0)


def _vector(text: str) -> list[float]:
    """A crude bag-of-words vector: equal words give near vectors, nothing more."""
    vector = [0.0] * 768
    vector[0] = 0.1
    text = re.sub(r"^(?:task: .*? \| query|title: .*? \| text): ", "", text)
    for word in re.findall(r"\w+", text.lower()):
        vector[sum(map(ord, word)) % 767 + 1] += 1.0
    size = sum(x * x for x in vector) ** 0.5
    return [x / size for x in vector]


def reply(
    answer: str,
    citations: str = "",
    *,
    status: str = "answered",
    names: str = "",
) -> str:
    return f"STATUS: {status}\nANSWER:\n{answer}\nCITATIONS:\n{citations}\nNAMES: {names}\nEND"


@pytest.fixture
def sarvam() -> FakeSarvam:
    return FakeSarvam()


@pytest.fixture
def app_client(database_url: str, sarvam: FakeSarvam) -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        database_url=SecretStr(database_url),
        supabase_url=SUPABASE,
        sarvam_api_key=SecretStr("test"),
    )
    app = create_app(settings)
    with TestClient(app) as client:
        http = httpx.AsyncClient(
            transport=httpx.MockTransport(sarvam), base_url="https://api.sarvam.ai"
        )
        app.state.sarvam = SarvamClient(settings, http)
        app.state.verifier.keys = SimpleNamespace(
            get_signing_key_from_jwt=lambda _: SimpleNamespace(key=KEY.public_key())
        )
        yield client


def make_token(user_id: uuid.UUID, **changes: Any) -> str:
    claims = {
        "sub": str(user_id),
        "aud": "authenticated",
        "role": "authenticated",
        "iss": f"{SUPABASE}/auth/v1",
        "exp": int(time.time()) + 600,
        **changes,
    }
    return jwt.encode(claims, KEY, algorithm="ES256")


class Reader:
    """A signed-in reader. Requests carry the reader's own token."""

    def __init__(self, client: TestClient, user_id: uuid.UUID) -> None:
        self.client = client
        self.id = user_id
        self.headers = {"authorization": f"Bearer {make_token(user_id)}"}

    def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        return self.client.request(method, f"/api/v1{path}", headers=self.headers, **kwargs)

    def ok(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self.request(method, path, **kwargs)
        assert response.is_success, response.text
        return response.json() if response.content else None

    def upload(self, data: bytes, name: str = "story.txt") -> httpx.Response:
        return self.request("POST", "/books", files={"file": (name, data)})

    def import_story(self, text: str = STORY) -> str:
        return self.upload(text.encode()).json()["book"]["id"]

    def open(self, book_id: str) -> str:
        session_id = str(uuid.uuid4())
        self.ok("POST", f"/books/{book_id}/sessions", json={"session_id": session_id})
        return session_id

    def passages(self, book_id: str) -> list[dict[str, Any]]:
        book = self.ok("GET", f"/books/{book_id}")
        return [
            passage
            for chapter in book["chapters"]
            for passage in self.ok("GET", f"/books/{book_id}/chapters/{chapter['ordinal']}")[
                "passages"
            ]
        ]

    def move(
        self,
        book_id: str,
        passage_id: str,
        movement: str = "read",
        key: str | None = None,
        **more: Any,
    ) -> dict[str, Any]:
        body = {
            "passage_id": passage_id,
            "movement": movement,
            "idempotency_key": key or uuid.uuid4().hex,
            **more,
        }
        return self.ok("PUT", f"/books/{book_id}/progress", json=body)

    def read_to(self, book_id: str, fragment: str) -> dict[str, Any]:
        """Open the book and read up to the passage that contains `fragment`."""
        self.open(book_id)
        passage = next(p for p in self.passages(book_id) if fragment in p["content"])
        self.move(book_id, passage["id"])
        return passage

    def ask(self, book_id: str, question: str, **more: Any) -> httpx.Response:
        body = {
            "question": question,
            "answer_language": "kn",
            "idempotency_key": uuid.uuid4().hex,
            **more,
        }
        return self.request("POST", f"/books/{book_id}/questions", json=body)


@pytest.fixture
def new_reader(app_client: TestClient, sql: Any) -> Callable[[], Reader]:
    def create() -> Reader:
        user_id = uuid.uuid4()
        sql("insert into auth.users (id, email) values (%s, %s)", user_id, f"{user_id}@test")
        sql("update profiles set is_synthetic = true where id = %s", user_id)
        return Reader(app_client, user_id)

    return create


@pytest.fixture
def reader(new_reader: Callable[[], Reader]) -> Reader:
    return new_reader()


@pytest.fixture
def shared_book(sql: Any, database_url: str) -> str:
    """A demonstration book: no owner, readable by everyone."""
    data = STORY.replace("Hampi", "Badami").encode()
    parsed, file_format = parse_file(data, "shared.txt")
    built = build_book(parsed, file_format, data, owner_id=None)
    with psycopg.connect(database_url, autocommit=True) as conn:
        for table, rows in (
            ("books", [built.book]),
            ("chapters", built.chapters),
            ("passages", built.passages),
        ):
            for row in rows:
                marks = ", ".join(["%s"] * len(row))
                conn.execute(
                    f"insert into {table} ({', '.join(row)}) values ({marks})"
                    " on conflict do nothing",
                    list(row.values()),
                )
    return str(built.book["id"])


__all__ = ["STORY", "CallLog", "FakeSarvam", "Reader", "make_token", "reply"]
