"""Fill the demo account of the sign-in page with a scripted reading history. It costs about INR 1.

    python -m scripts.demo_history [https://host]             # does nothing when it has a history
    python -m scripts.demo_history [https://host] --reset     # deletes the history first

Everyone can open this account, so a visitor can change it. Run it with --reset to repair it. The
history is a script, not the reading of a person. The account is marked is_synthetic. After the
sign-in it uses only the public API, like a reader.
"""

from __future__ import annotations

import asyncio
import sys
import uuid
from typing import Any

import httpx

from scripts.live_check import AUTH, ENV, Check, owner_sql, sign_in
from scripts.memory_check import Person

# The sign-in page shows the same two values: web/lib/demo.ts.
EMAIL = "reader@example.test"
PASSWORD = "long-enough"  # noqa: S105 - the page shows it to everyone.

HISTORY = (
    (
        "Alice",
        "Down, down, down. Would the fall never come to an end?",
        "The slow fall down the well reminds me of waiting at a bus stand at night.",
    ),
    (
        "Alice",
        "the cause of this was the fan she was holding",
        "Some days I also feel smaller than I am, without knowing the reason.",
    ),
    (
        "Home",
        "The feeling of shrinking, which I had about my own lack",
        "She feels small because of how she looks. My cousin says the same about herself.",
    ),
    (
        "Alice",
        "Just as she said this, she noticed that one of the trees had a door",
        "Now she plans her steps and gets into the garden. She learned from the first time.",
    ),
    (
        "Home",
        "The passage from the narrow to the larger world is stormy",
        "He gives her freedom and is still afraid of losing her. That looks honest to me.",
    ),
)


NOTES = {
    "Down, down, down. Would the fall never come to an end?": "Is she falling, or dreaming?",
    "the cause of this was the fan she was holding": None,
    "The feeling of shrinking, which I had about my own lack": "Compare with Alice and the fan.",
}
QUESTIONS = {
    "Down, down, down. Would the fall never come to an end?": (
        ("en", "Why does the fall take so long?"),
        ("kn", "ಆಲಿಸ್ ಬೀಳುವಾಗ ಏನು ಯೋಚಿಸುತ್ತಾಳೆ?"),
    ),
    "The passage from the narrow to the larger world is stormy": (
        ("hi", "यहाँ बड़ी दुनिया का क्या मतलब है?"),
    ),
}
WISH = "Short answers please, with an example from daily life."


async def read_to(check: Check, book: str, words: str) -> list[dict[str, Any]]:
    """Read in steps, as a reader does: the app takes a long jump for a jump, not for reading."""
    text: list[dict[str, Any]] = []
    for ordinal in range(1, 9):
        chapter = await check.json("GET", f"/books/{book}/chapters/{ordinal}")
        text += chapter["passages"]
        place = next((n for n, p in enumerate(text) if words in p["content"]), None)
        if place is not None:
            for passage in text[80:place:80]:
                await check.json(
                    "PUT",
                    f"/books/{book}/progress",
                    json={
                        "passage_id": passage["id"],
                        "movement": "read",
                        "idempotency_key": uuid.uuid4().hex,
                    },
                )
            return text
    raise SystemExit(f"Not found in the first chapters: {words}")


async def token() -> str:
    """Signs in, and makes the account when it is not there."""
    key = ENV["SUPABASE_PUBLISHABLE_KEY"]
    async with httpx.AsyncClient(timeout=30) as http:
        try:
            return await sign_in(http, EMAIL, PASSWORD, key)
        except httpx.HTTPStatusError:
            made = await http.post(
                f"{AUTH}/signup",
                headers={"apikey": key},
                json={"email": EMAIL, "password": PASSWORD},
            )
            made.raise_for_status()  # A visitor changed the password when this fails.
            return await sign_in(http, EMAIL, PASSWORD, key)


async def main(url: str, *, reset: bool) -> None:
    headers = {"authorization": f"Bearer {await token()}"}
    owner_sql(
        "update profiles set is_synthetic = true, display_name = %s"
        " where id = (select id from auth.users where email = %s)",
        "Demonstration reader (scripted)",
        EMAIL,
    )
    async with httpx.AsyncClient(base_url=url, timeout=90) as http:
        check = Check(http, headers)
        if reset:
            # A visitor can have changed these. The deletion comes last, so no entry tells of it.
            await check.json("PATCH", "/companion/settings", json={"daily_minutes": 15})
            english = {
                "event_type": "PREFERENCE_STATED",
                "preference": "answer_language",
                "value": "en",
            }
            await check.json(
                "POST",
                "/statements",
                json={"statement": english, "idempotency_key": uuid.uuid4().hex},
            )
            await check.json("DELETE", "/history")
        elif (await check.json("GET", "/history?type=reflection&limit=1"))["reflections"]:
            print("The account has a history. Use --reset to make it again.")
            return
        shelf = await check.json("GET", "/books")
        if reset:
            for book in shelf:
                if book["current_seq"]:  # A visitor can have hidden the briefing of today.
                    body = {"book_id": book["id"], "hidden": False}
                    await check.json("PUT", "/companion/briefing/hidden", json=body)
        for name, place, words in HISTORY:
            book = next(b["id"] for b in shelf if name in b["title"])
            person = Person(check, book, await read_to(check, book, place))
            await person.open(place)
            await person.reflect(words, place)
            if place in NOTES:
                mark = {"id": str(uuid.uuid4()), "note": NOTES[place]}
                await check.json(
                    "POST",
                    f"/books/{book}/highlights",
                    json={**person.words(place), **mark, "session_id": person.session},
                )
            for language, question in QUESTIONS.get(place, ()):
                await person.ask(question, place, language)
            await person.close()
            print("Read:", place)
        await person.state(
            {"event_type": "PREFERENCE_STATED", "preference": "in_own_words", "value": WISH}
        )
        await person.look()
        print("Links:", (await check.json("POST", "/connections/refresh"))["outcome"])


if __name__ == "__main__":
    hosts = [a for a in sys.argv[1:] if a != "--reset"]
    asyncio.run(
        main(hosts[0] if hosts else "https://mitro-reads.vercel.app", reset="--reset" in sys.argv)
    )
