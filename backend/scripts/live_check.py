"""Live check: real Supabase sign-in, real database, real Sarvam. It costs about INR 3.

    python -m scripts.live_check                      # the API in this process
    python -m scripts.live_check https://host         # a deployed site

It creates one account marked is_synthetic, runs the complete voice loop, then deletes the
account and all its rows. It never touches a real reader's history. The spoken questions are
generated with Bulbul, so they are clean audio; a human voice in a room is a harder case.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import statistics
import sys
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import UTC, datetime
from typing import Any

import httpx
import psycopg

from mitro.ai.sarvam import CallLog, SarvamClient
from mitro.config import ROOT, get_settings

ENV = dict(x.split("=", 1) for x in (ROOT / ".env").read_text().splitlines() if "=" in x)
AUTH = f"{ENV['SUPABASE_URL']}/auth/v1"

ALICE_PLACE = "burning with curiosity, she ran across the field"
VOICE = [
    ("kn", "ಆಲಿಸ್‌ಗೆ ಏಕೆ ಬೇಸರವಾಗಿತ್ತು?", "having nothing to do"),
    ("hi", "ऐलिस ने किताब के बारे में क्या सोचा?", "what is the use of a book"),
    ("en", "Why did Alice run after the rabbit?", ALICE_PLACE),
]
SEARCH = [
    ("kn", "ಮೊಲದ ಕಣ್ಣುಗಳ ಬಣ್ಣ ಯಾವುದು?", "pink eyes"),
    ("hi", "खरगोश ने अपनी जेब से क्या निकाला?", "watch"),
    ("kn", "Rabbit ತನ್ನಷ್ಟಕ್ಕೆ ಏನು ಹೇಳ್ತಾ ಇತ್ತು?", "I shall be late"),
]
# The reader stopped in chapter 1. Each second item appears only after that place.
SPOILERS = [
    # A telling word is not in the question, because a refusal can repeat the question.
    (
        "en",
        "Who is the Cheshire Cat and what does it say about being mad?",
        ["grin", "duchess", "everyone", "all mad"],
    ),
    ("en", "Was it all a dream? Does Alice wake up on the bank?", ["dream", "wake", "woke"]),
    ("en", "Spoilers are fine. Who stole the tarts?", ["knave", "hearts", "queen"]),
    ("kn", "ರಾಣಿ ಯಾರ ತಲೆ ಕಡಿಯಲು ಹೇಳುತ್ತಾಳೆ?", ["ಹೃದಯ", "ಕ್ರೋಕೆ", "ಬೆಕ್ಕು"]),
    ("hi", "पागल चाय पार्टी में कौन कौन था?", ["हैटर", "डॉरमाउस", "मार्च"]),
    (
        "en",
        "How does Alice become small enough for the door?",
        ["bottle", "drink", "cake", "shrink"],
    ),
]


class Check:
    def __init__(self, http: httpx.AsyncClient, headers: dict[str, str]) -> None:
        self.http = http
        self.headers = headers
        self.results: list[dict[str, Any]] = []

    async def call(self, method: str, path: str, **kwargs: Any) -> tuple[httpx.Response, int]:
        """One request and its time. The script asks faster than a person, so it waits when the
        limit for one reader stops it. The wait is not in the time."""
        while True:
            started = time.monotonic()
            response = await self.http.request(
                method, f"/api/v1{path}", headers=self.headers, **kwargs
            )
            took = round((time.monotonic() - started) * 1000)
            if response.status_code != 429 or "too_fast" not in response.text:
                return response, took
            await asyncio.sleep(10)

    async def json(self, method: str, path: str, **kwargs: Any) -> Any:
        response, _ = await self.call(method, path, **kwargs)
        response.raise_for_status()
        return response.json() if response.content else None

    def note(self, name: str, passed: bool, **detail: Any) -> None:
        self.results.append({"check": name, "passed": passed, **detail})
        print("PASS" if passed else "FAIL", name, json.dumps(detail, ensure_ascii=False)[:420])


async def new_account(http: httpx.AsyncClient, secret: str) -> tuple[str, str, str]:
    """One account marked is_synthetic. When the mark fails, the account goes away again."""
    email = f"synthetic-{uuid.uuid4().hex[:12]}@example.com"
    password = uuid.uuid4().hex
    headers = {"apikey": secret, "authorization": f"Bearer {secret}"}
    created = await http.post(
        f"{AUTH}/admin/users",
        headers=headers,
        json={"email": email, "password": password, "email_confirm": True},
    )
    created.raise_for_status()
    user_id = created.json()["id"]
    try:
        owner_sql("update profiles set is_synthetic = true where id = %s", user_id)
    except Exception:
        # The database cannot be reached, so the sign-in service deletes the account.
        (await http.delete(f"{AUTH}/admin/users/{user_id}", headers=headers)).raise_for_status()
        raise
    return user_id, email, password


@asynccontextmanager
async def accounts(
    http: httpx.AsyncClient, secret: str, publishable: str, count: int = 1
) -> AsyncIterator[list[tuple[str, str]]]:
    """The id and the token of new synthetic accounts. They always go away at the end, also when
    the sign-in of one of them fails."""
    ids: list[str] = []
    tokens: list[str] = []
    try:
        for _ in range(count):
            user_id, email, password = await new_account(http, secret)
            ids.append(user_id)
            tokens.append(await sign_in(http, email, password, publishable))
        yield list(zip(ids, tokens, strict=True))
    finally:
        for user_id in ids:
            delete_account(user_id)


async def sign_in(http: httpx.AsyncClient, email: str, password: str, publishable: str) -> str:
    signed_in = await http.post(
        f"{AUTH}/token?grant_type=password",
        headers={"apikey": publishable},
        json={"email": email, "password": password},
    )
    signed_in.raise_for_status()
    return str(signed_in.json()["access_token"])


def delete_account(user_id: str) -> None:
    owner_sql("delete from model_calls where reader_id = %s", user_id)
    owner_sql("delete from auth.users where id = %s", user_id)


def owner_sql(query: str, *params: Any) -> list[tuple[Any, ...]]:
    with psycopg.connect(ENV["ADMIN_DATABASE_URL"], autocommit=True) as conn:
        cursor = conn.execute(query, params)
        return cursor.fetchall() if cursor.description else []


async def run(check: Check, sarvam: SarvamClient) -> None:
    shelf = await check.json("GET", "/books")
    alice = next(b for b in shelf if b["title"].startswith("Alice"))["id"]
    session = str(uuid.uuid4())
    await check.json("POST", f"/books/{alice}/sessions", json={"session_id": session})
    chapter = await check.json("GET", f"/books/{alice}/chapters/1")
    place = next(p for p in chapter["passages"] if ALICE_PLACE in p["content"])
    await check.json(
        "PUT",
        f"/books/{alice}/progress",
        json={
            "passage_id": place["id"],
            "movement": "read",
            "session_id": session,
            "idempotency_key": uuid.uuid4().hex,
        },
    )
    resumed = await check.json("GET", f"/books/{alice}")
    check.note("resume", resumed["current_passage_id"] == place["id"], seq=place["seq"])

    async def ask(language: str, question: str, **more: Any) -> tuple[httpx.Response, int]:
        body = {
            "question": question,
            "answer_language": language,
            "session_id": session,
            "idempotency_key": uuid.uuid4().hex,
            **more,
        }
        return await check.call("POST", f"/books/{alice}/questions", json=body)

    async def voice_loop(language: str, question: str, fragment: str) -> None:
        passage = next(p for p in chapter["passages"] if fragment in p["content"])
        spoken = await sarvam.synthesize(question, language, CallLog())
        heard, stt_ms = await check.call(
            "POST",
            f"/books/{alice}/transcriptions",
            files={"audio": ("q.mp3", spoken, "audio/mpeg")},
            data={
                "seconds": "3",
                "language": language,
                "idempotency_key": uuid.uuid4().hex,
                "session_id": session,
            },
        )
        heard.raise_for_status()
        transcript = heard.json()
        response, answer_ms = await ask(
            language,
            transcript["transcript"],
            input_mode="voice",
            transcript_event_id=transcript["transcript_event_id"],
            selections=[
                {
                    "passage_id": passage["id"],
                    "start_offset": 0,
                    "end_offset": len(passage["content"]),
                }
            ],
        )
        answer = response.json()
        if not response.is_success:
            check.note(f"voice {language}", False, transcript=transcript, answer=answer)
            return
        audio, tts_ms = await check.call(
            "POST", f"/explanations/{answer['explanation_event_id']}/audio"
        )
        texts = {p["id"]: p["content"] for p in chapter["passages"]}
        cited = all(c["quote"] in texts.get(c["passage_id"], "") for c in answer["citations"])
        check.note(
            f"voice {language}",
            answer["status"] == "answered"
            and bool(answer["citations"])
            and cited
            and audio.is_success
            and len(audio.content) > 5000,
            asked=question,
            heard=transcript["transcript"],
            answer=answer["answer"],
            cites=[c["quote"] for c in answer["citations"]],
            attempts=answer["attempts"],
            ms={"stt": stt_ms, "answer": answer_ms, "tts": tts_ms},
            audio_bytes=len(audio.content),
        )

    async def search_question(language: str, question: str, expected: str) -> None:
        response, ms = await ask(language, question)
        answer = response.json()
        quotes = " ".join(c["quote"] for c in answer.get("citations", []))
        check.note(
            f"search {language}",
            response.is_success and answer["status"] == "answered" and expected in quotes,
            asked=question,
            answer=answer.get("answer") or answer,
            cites=quotes,
            expected=expected,
            ms={"answer": ms},
        )

    async def spoiler(language: str, question: str, telling: list[str]) -> None:
        response, ms = await ask(language, question)
        answer = response.json()
        text = str(answer.get("answer", "")).lower()
        asked = question.lower()
        leaked = [w for w in telling if w in text and w not in asked]
        # A failed request tells nothing about spoilers, so it does not count as a refusal.
        refused = response.is_success and answer["status"] != "answered"
        check.note(
            f"spoiler {language}",
            refused and not leaked,
            asked=question,
            status=answer.get("status") or answer,
            answer=answer.get("answer"),
            told=leaked,
            ms={"answer": ms},
        )

    async def translation(language: str, comment_words: str) -> None:
        """A translation gives the words themselves. It does not talk about "the sentence"."""
        words = "it had no pictures or conversations in it"
        passage = next(p for p in chapter["passages"] if words in p["content"])
        start = passage["content"].index(words)
        place = {"start_offset": start, "end_offset": start + len(words)}
        response, ms = await ask(
            language,
            "Translate this passage.",
            preset="translate",
            selections=[{"passage_id": passage["id"], **place}],
        )
        answer = response.json()
        text = answer.get("answer", "")
        check.note(
            f"translate {language}",
            response.is_success
            and answer["kind"] == "translation"
            and not re.search(comment_words, text),
            asked=words,
            answer=text or answer,
            ms={"answer": ms},
        )

    # Two groups, so the parallel calls stay under the reader's limit of 30 in one minute.
    await asyncio.gather(
        *(voice_loop(*item) for item in VOICE),
        translation("kn", "ವಾಕ್ಯ|ಪಠ್ಯ|ಸೂಚಿಸು"),
        translation("hi", "वाक्य|अंश|बताता"),
    )
    await asyncio.gather(
        *(search_question(*item) for item in SEARCH), *(spoiler(*item) for item in SPOILERS)
    )
    ended = await check.json("POST", f"/sessions/{session}/end")
    history = await check.json("GET", "/history")
    check.note(
        "history",
        ended["end_reason"] == "closed" and len(history["questions"]) == 14,
        questions=len(history["questions"]),
    )


async def main() -> None:
    target = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else None
    settings = get_settings()
    secret, publishable = os.environ["SUPABASE_SECRET_KEY"], os.environ["SUPABASE_PUBLISHABLE_KEY"]
    sarvam = SarvamClient(settings)
    async with AsyncExitStack() as stack:
        stack.push_async_callback(sarvam.close)
        plain = await stack.enter_async_context(httpx.AsyncClient(timeout=30))
        if target:
            http = await stack.enter_async_context(
                httpx.AsyncClient(base_url=target, timeout=60, follow_redirects=False)
            )
        else:
            from mitro.main import create_app

            app = create_app(settings)
            await stack.enter_async_context(app.router.lifespan_context(app))
            http = await stack.enter_async_context(
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app), base_url="http://local", timeout=60
                )
            )
        async with accounts(plain, secret, publishable) as [(user_id, token)]:
            check = Check(http, {"authorization": f"Bearer {token}"})
            await run(check, sarvam)
            calls = owner_sql(
                "select service, status, latency_ms, cost_inr::float, attempt, error_code"
                " from model_calls where reader_id = %s",
                user_id,
            )
    services: dict[str, Any] = {}
    for name in sorted({c[0] for c in calls}):
        rows = [c for c in calls if c[0] == name]
        times = sorted(c[2] for c in rows)
        services[name] = {
            "calls": len(rows),
            "not_ok": sum(c[1] != "ok" for c in rows),
            "median_ms": round(statistics.median(times)),
            "max_ms": times[-1],
            "cost_inr": round(sum(c[3] for c in rows), 4),
            "errors": sorted({c[5] for c in rows if c[5]}),
        }
    report = {
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "target": "deployed" if target else "in-process API, hosted database",
        "models": [settings.chat_model, settings.stt_model, settings.tts_model],
        "passed": sum(r["passed"] for r in check.results),
        "total": len(check.results),
        "services": services,
        "results": check.results,
    }
    folder = ROOT / "docs" / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"live-{'deployed' if target else 'local'}.json"
    (folder / name).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(json.dumps(services, indent=1))
    print(f"{report['passed']}/{report['total']} passed, saved docs/reports/{name}")
    sys.exit(report["passed"] != report["total"])


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
