from __future__ import annotations

import asyncio
import logging
from typing import Any
from uuid import UUID

from mitro import events
from mitro.ai.limits import enforce_limits
from mitro.ai.sarvam import EMBEDDING_PER_TOKEN, CallLog, SarvamClient, SarvamError
from mitro.db import Connection, Database
from mitro.errors import ApiError, not_found
from mitro.ingestion import BuiltBook, IngestionError, build_book, parse_file

logger = logging.getLogger(__name__)

EMBED_BATCH = 64
EMBED_PARALLEL = 4
EMBED_TIMEOUT_SECONDS = 40

INSERT_BATCH = 400

_CHAPTER_TYPES = {
    "id": "uuid",
    "book_id": "uuid",
    "ordinal": "int",
    "title": "text",
    "first_seq": "int",
    "last_seq": "int",
    "source_location": "jsonb",
}
_PASSAGE_TYPES = {
    "id": "uuid",
    "book_id": "uuid",
    "chapter_id": "uuid",
    "seq": "int",
    "ordinal": "int",
    "stable_key": "text",
    "kind": "text",
    "content": "text",
    "text_hash": "text",
    "source_location": "jsonb",
    "embedding": "extensions.vector",
}

_BOOK = """
select b.id, b.title, b.author, b.language, b.format, b.edition_hash, b.edition_label,
  b.rights_note, b.chapter_count, b.passage_count, b.word_count, b.created_at,
  b.owner_id is not null as imported,
  p.current_seq, p.current_passage_id, p.furthest_seq, p.completed_at,
  p.updated_at as last_read_at, c.ordinal as current_chapter, c.title as current_chapter_title
from books b
left join reading_progress p on p.book_id = b.id and p.reader_id = %(reader)s
left join chapters c on c.book_id = b.id and p.current_seq between c.first_seq and c.last_seq
"""


async def list_books(conn: Connection, reader_id: UUID) -> list[dict[str, Any]]:
    return await (
        await conn.execute(
            f"{_BOOK} order by p.updated_at desc nulls last, b.created_at desc, b.title",
            {"reader": reader_id},
        )
    ).fetchall()


async def get_book(conn: Connection, reader_id: UUID, book_id: UUID) -> dict[str, Any]:
    row = await (
        await conn.execute(f"{_BOOK} where b.id = %(book)s", {"reader": reader_id, "book": book_id})
    ).fetchone()
    if row is None:
        raise not_found("This book")
    return row


async def list_chapters(conn: Connection, book_id: UUID) -> list[dict[str, Any]]:
    return await (
        await conn.execute(
            "select id, ordinal, title, first_seq, last_seq from chapters"
            " where book_id = %s order by ordinal",
            (book_id,),
        )
    ).fetchall()


async def get_chapter(conn: Connection, book_id: UUID, ordinal: int) -> dict[str, Any]:
    chapter = await (
        await conn.execute(
            "select id, ordinal, title, first_seq, last_seq from chapters"
            " where book_id = %s and ordinal = %s",
            (book_id, ordinal),
        )
    ).fetchone()
    if chapter is None:
        raise not_found("This chapter")
    passages = await (
        await conn.execute(
            "select id, seq, stable_key, kind, content, source_location from passages"
            " where chapter_id = %s order by seq",
            (chapter["id"],),
        )
    ).fetchall()
    return {**chapter, "passages": passages}


async def check_passage(conn: Connection, passage_id: UUID, book_id: UUID | None) -> None:
    """A foreign key does not look at the owner of a passage, or at its book. This does."""
    found = await conn.execute(
        "select 1 from passages where id = %s and (%s::uuid is null or book_id = %s)",
        (passage_id, book_id, book_id),
    )
    if await found.fetchone() is None:
        raise not_found("This passage")


async def import_book(
    db: Database, sarvam: SarvamClient, reader_id: UUID, data: bytes, filename: str
) -> tuple[dict[str, Any], bool]:
    """Import one file for one reader. The same edition again returns the first copy."""

    def build() -> BuiltBook:
        parsed, file_format = parse_file(data, filename)
        return build_book(parsed, file_format, data, owner_id=reader_id)

    try:
        built = await asyncio.to_thread(build)
    except IngestionError as error:
        raise ApiError(422, error.code, error.message) from error

    book_id = built.book["id"]
    async with db.reader_tx(reader_id) as conn:
        if await _exists(conn, book_id):
            return await get_book(conn, reader_id, book_id), False
    log = CallLog()
    # About four characters for a token. Three keeps the hold above the cost.
    hold = sum(len(p["content"]) for p in built.passages) / 3 * EMBEDDING_PER_TOKEN
    try:
        async with db.reader_tx(reader_id) as conn:
            await enforce_limits(conn, reader_id, sarvam, log, hold)
    except ApiError:
        logger.info("no paid vectors for book %s: a limit is reached", book_id)
    else:
        await add_embeddings(built, sarvam, log)
    async with db.reader_tx(reader_id) as conn:
        created = await insert_book(conn, built)
        if created:
            await events.record(
                conn,
                reader_id,
                events.BookImported(
                    title=built.book["title"],
                    format=built.book["format"],
                    edition_hash=built.book["edition_hash"],
                    passage_count=built.book["passage_count"],
                ),
                f"import:{book_id}",
                book_id=book_id,
            )
        await log.save(conn, reader_id)
        return await get_book(conn, reader_id, book_id), created


async def _exists(conn: Connection, book_id: UUID) -> bool:
    row = await (await conn.execute("select 1 from books where id = %s", (book_id,))).fetchone()
    return row is not None


async def add_embeddings(built: BuiltBook, sarvam: SarvamClient, log: CallLog) -> bool:
    """Best effort. Without vectors the book still works, with full-text search only."""
    titles = {c["id"]: c["title"] for c in built.chapters}
    targets = [p for p in built.passages if p["kind"] in ("text", "verse")]
    batches = [targets[i : i + EMBED_BATCH] for i in range(0, len(targets), EMBED_BATCH)]
    gate = asyncio.Semaphore(EMBED_PARALLEL)

    async def run(batch: list[dict[str, Any]]) -> None:
        async with gate:
            vectors = await sarvam.embed(
                [f"title: {titles[p['chapter_id']]} | text: {p['content']}" for p in batch], log
            )
        for passage, vector in zip(batch, vectors, strict=True):
            passage["embedding"] = "[" + ",".join(f"{x:.6f}" for x in vector) + "]"

    try:
        async with asyncio.timeout(EMBED_TIMEOUT_SECONDS), asyncio.TaskGroup() as group:
            for batch in batches:
                group.create_task(run(batch))
    except (TimeoutError, ExceptionGroup) as error:
        failures = error.exceptions if isinstance(error, ExceptionGroup) else [error]
        if not all(isinstance(e, SarvamError | TimeoutError) for e in failures):
            raise
        logger.warning("embeddings incomplete for book %s: %s", built.book["id"], failures[0])
        return False
    return True


async def insert_book(conn: Connection, built: BuiltBook) -> bool:
    columns = list(built.book)
    row = await (
        await conn.execute(
            f"insert into books ({', '.join(columns)}) values ({', '.join(['%s'] * len(columns))})"
            " on conflict do nothing returning id",
            list(built.book.values()),
        )
    ).fetchone()
    if row is None:
        return False
    # COPY is not allowed under row level security, so rows go in as arrays, in batches.
    for table, types, rows in (
        ("chapters", _CHAPTER_TYPES, built.chapters),
        ("passages", _PASSAGE_TYPES, built.passages),
    ):
        arrays = ", ".join(f"%s::text[]::{kind}[]" for kind in types.values())
        statement = f"insert into {table} ({', '.join(types)}) select * from unnest({arrays})"
        for start in range(0, len(rows), INSERT_BATCH):
            batch = rows[start : start + INSERT_BATCH]
            await conn.execute(
                statement,
                [[_as_text(row.get(name)) for row in batch] for name in types],
            )
    return True


def _as_text(value: Any) -> str | None:
    return None if value is None else str(value)


async def delete_book(conn: Connection, reader_id: UUID, book_id: UUID) -> None:
    result = await conn.execute(
        "delete from books where id = %s and owner_id = %s", (book_id, reader_id)
    )
    if result.rowcount == 0:
        raise not_found("This imported book")


async def search_book(
    conn: Connection, book_id: UUID, text: str, limit_seq: int
) -> list[dict[str, Any]]:
    """Reader's own word search. It shows only the part of the book that is already read."""
    return await (
        await conn.execute(
            "select p.id as passage_id, p.seq, c.ordinal as chapter, c.title as chapter_title,"
            ' ts_headline(\'english\', p.content, q, \'StartSel="", StopSel="", MaxWords=24,'
            " MinWords=12') as excerpt"
            " from passages p join chapters c on c.id = p.chapter_id,"
            " websearch_to_tsquery('english', %s) q"
            " where p.book_id = %s and p.seq <= %s and p.search @@ q"
            " order by p.seq limit 50",
            (text, book_id, limit_seq),
        )
    ).fetchall()
