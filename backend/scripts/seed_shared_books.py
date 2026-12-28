"""Put the demonstration books on every reader's shelf. Safe to run again.

A second run pays only for the vectors that the first run could not store.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from mitro.ai.sarvam import CallLog, SarvamClient
from mitro.config import ROOT, get_settings
from mitro.db import Connection
from mitro.ingestion import build_book, parse_file
from mitro.ingestion.build import BuiltBook
from mitro.reading.books import add_embeddings, insert_book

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
            print(await seed(url, sarvam, data, name, rights))
    finally:
        await sarvam.close()


async def seed(url: str, sarvam: SarvamClient, data: bytes, name: str, rights: str) -> str:
    """Store one book, or only the vectors that it still needs. Return what the database has."""
    parsed, file_format = parse_file(data, name)
    built = build_book(parsed, file_format, data, owner_id=None, rights_note=rights)
    async with await psycopg.AsyncConnection.connect(url, row_factory=dict_row) as conn:
        stored = await _vectors(conn, built.book["id"])
    without = [p for p in built.passages if not stored.get(p["id"])]
    log = CallLog()
    if any(p["kind"] in ("text", "verse") for p in without):
        await add_embeddings(BuiltBook(built.book, built.chapters, without), sarvam, log)
    async with await psycopg.AsyncConnection.connect(url, row_factory=dict_row) as conn:
        created = await insert_book(conn, built)
        if not created:
            for passage in without:
                if vector := passage.get("embedding"):
                    await conn.execute(
                        "update passages set embedding = %s::extensions.vector where id = %s",
                        (vector, passage["id"]),
                    )
            # A newer importer can keep the lines of a verse. The id and the length stay the same.
            for passage in built.passages:
                await conn.execute(
                    "update passages set content = %s, kind = %s, text_hash = %s"
                    " where id = %s and text_hash <> %s",
                    (*(passage[k] for k in ("content", "kind", "text_hash", "id", "text_hash")),),
                )
        stored = await _vectors(conn, built.book["id"])
    missing = sum(p["kind"] in ("text", "verse") and not stored[p["id"]] for p in built.passages)
    return (
        f"{built.book['title']}: {'added' if created else 'already there'},"
        f" {built.book['chapter_count']} chapters, {built.book['passage_count']} passages,"
        f" vectors {f'incomplete ({missing} are missing)' if missing else 'complete'},"
        f" INR {log.cost_inr:.4f}"
    )


async def _vectors(conn: Connection, book_id: UUID) -> dict[UUID, bool]:
    """For each stored passage of the book: does it have a vector?"""
    rows = await (
        await conn.execute(
            "select id, embedding is not null as has_vector from passages where book_id = %s",
            (book_id,),
        )
    ).fetchall()
    return {row["id"]: row["has_vector"] for row in rows}


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
