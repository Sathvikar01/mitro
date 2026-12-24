"""Put the demonstration books on every reader's shelf. Safe to run again."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from serene_reads.ai.sarvam import CallLog, SarvamClient
from serene_reads.config import ROOT, get_settings
from serene_reads.ingestion import build_book, parse_file
from serene_reads.reading.books import add_embeddings, insert_book

RIGHTS = {
    "alices-adventures-in-wonderland.epub": "Public domain. Lewis Carroll (1832-1898), 1865.",
    "the-home-and-the-world.txt": (
        "Public domain. Rabindranath Tagore (1861-1941), translated by Surendranath Tagore"
        " (1872-1940), published 1919."
    ),
}


async def main() -> None:
    env = dict(x.split("=", 1) for x in (ROOT / ".env").read_text().splitlines() if "=" in x)
    url = os.environ.get("ADMIN_DATABASE_URL") or env["ADMIN_DATABASE_URL"]
    sarvam = SarvamClient(get_settings())
    try:
        for name, rights in RIGHTS.items():
            data = (Path(ROOT) / "demo-books" / name).read_bytes()
            parsed, file_format = parse_file(data, name)
            built = build_book(parsed, file_format, data, owner_id=None, rights_note=rights)
            log = CallLog()
            complete = await add_embeddings(built, sarvam, log)
            async with await psycopg.AsyncConnection.connect(url, row_factory=dict_row) as conn:
                created = await insert_book(conn, built)
            print(
                f"{built.book['title']}: {'added' if created else 'already there'},"
                f" {built.book['chapter_count']} chapters, {built.book['passage_count']} passages,"
                f" vectors {'complete' if complete else 'incomplete'}, INR {log.cost_inr:.4f}"
            )
    finally:
        await sarvam.close()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
