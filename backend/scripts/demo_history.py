"""Make one demonstration account with a scripted reading history. It costs less than INR 1.

    python -m scripts.demo_history [https://host]     # prints {"id", "email", "password"}
    python -m scripts.synthetic_account delete <id>   # removes it with everything it made

The history is a script, not the reading of a person. The account is marked is_synthetic and its
name says so on each screen that shows it. It uses only the public API, like a reader.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import uuid
from typing import Any

import httpx

from scripts.live_check import Check, new_account, owner_sql, sign_in
from scripts.memory_check import Person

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


async def main(url: str) -> None:
    async with httpx.AsyncClient(timeout=30) as plain:
        user_id, email, password = await new_account(plain, os.environ["SUPABASE_SECRET_KEY"])
        token = await sign_in(plain, email, password, os.environ["SUPABASE_PUBLISHABLE_KEY"])
    owner_sql(
        "update profiles set is_synthetic = true, display_name = %s where id = %s",
        "Demonstration reader (scripted)",
        user_id,
    )
    # Printed first, so the account can be deleted also when a later step fails.
    print(json.dumps({"id": user_id, "email": email, "password": password}), flush=True)
    async with httpx.AsyncClient(base_url=url, timeout=60) as http:
        check = Check(http, {"authorization": f"Bearer {token}"})
        shelf = await check.json("GET", "/books")
        for name, place, words in HISTORY:
            book = next(b["id"] for b in shelf if name in b["title"])
            person = Person(check, book, await read_to(check, book, place))
            await person.open(place)
            await person.reflect(words, place)
            await person.close()
        await person.look()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "https://serene-reads.vercel.app"))
