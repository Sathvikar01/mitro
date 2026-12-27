"""Does the search find the passage that holds the answer? Development questions only.

    python -m scripts.retrieval_eval

It needs the same settings as scripts.companion_eval, and costs less than INR 1.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import uuid

import psycopg

from mitro.ai import retrieval
from mitro.ai.sarvam import CallLog
from mitro.config import ROOT
from scripts.companion_eval import SAME, World

VARIANTS = [(7, 1), (7, 2), (10, 1), (10, 2), (14, 1), (14, 2)]  # Passages, neighbours.


async def main() -> None:
    rows = json.loads((ROOT / "backend/evals/companion/questions.json").read_text("utf-8"))
    server, database = os.environ["TEST_DATABASE_URL"], f"eval_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(server, autocommit=True) as conn:
        conn.execute(f'create database "{database}"')
    world = World(psycopg.conninfo.make_conninfo(server, dbname=database))
    try:
        reach = {b: [r["read_to"] for r in rows if r["book"] == b] for b in ("alice", "home")}
        await world.open(reach)
        queries = {}
        for row in rows:
            book = world.passages[row["book"]][0]["book_id"]
            limit = world.find(row["book"], row["read_to"])["seq"]
            async with world.db.reader_tx(uuid.uuid4()) as conn:
                names = await retrieval.names_in(conn, book, limit)
            queries[row["id"]] = await retrieval.prepare_query(
                row["question"], world.sarvam, CallLog(), names
            )
        for top, window in VARIANTS:
            retrieval.TOP_PASSAGES, retrieval.WINDOW = top, window
            missed, size = [], 0
            for row in rows:
                book = world.passages[row["book"]][0]["book_id"]
                limit = world.find(row["book"], row["read_to"])["seq"]
                async with world.db.reader_tx(uuid.uuid4()) as conn:
                    found = await retrieval.search(conn, book, limit, queries[row["id"]])
                text = "\n".join(p.content for p in found)
                size += len(text)
                if row["target"].translate(SAME) not in text.translate(SAME):
                    missed.append(row["id"])
            print(top, window, f"found {len(rows) - len(missed)}/{len(rows)}",
                  "characters", size // len(rows), "missed", missed)  # fmt: skip
        for row in rows:
            print(row["id"], row["target"][:40], "<-", queries[row["id"]].english)
    finally:
        await world.db.pool.close()
        await world.sarvam.close()
        with psycopg.connect(server, autocommit=True) as conn:
            conn.execute(f'drop database "{database}" with (force)')


if __name__ == "__main__":
    # psycopg cannot use the default event loop of Windows.
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(main(), loop_factory=factory)
