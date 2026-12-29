from __future__ import annotations

import hashlib
from typing import Any
from uuid import UUID

from mitro import events
from mitro.db import Connection
from mitro.errors import ApiError, not_found
from mitro.memory import writer
from mitro.reading.text import utf16_slice

_COLUMNS = "id, book_id, passage_id, start_offset, end_offset, quote, note, created_at, updated_at"


_SHOWN = """
select h.id, h.book_id, h.passage_id, h.start_offset, h.end_offset, h.quote, h.note,
  h.created_at, h.updated_at, p.seq, c.ordinal as chapter, c.title as chapter_title,
  b.title as book_title
from highlights h join passages p on p.id = h.passage_id join chapters c on c.id = p.chapter_id
join books b on b.id = h.book_id
"""


async def list_highlights(
    conn: Connection, reader_id: UUID, book_id: UUID, chapter: int | None = None
) -> list[dict[str, Any]]:
    """Every highlight of one chapter. Without a chapter: the newest ones of the book."""
    return await (
        await conn.execute(
            f"{_SHOWN} where h.reader_id = %(reader)s and h.book_id = %(book)s"
            " and (%(chapter)s::int is null or c.ordinal = %(chapter)s)"
            " order by h.created_at desc, h.id desc limit %(limit)s",
            {
                "reader": reader_id,
                "book": book_id,
                "chapter": chapter,
                "limit": 500 if chapter is None else None,
            },
        )
    ).fetchall()


async def highlights_of(conn: Connection, reader_id: UUID, ids: list[UUID]) -> list[dict[str, Any]]:
    return await (
        await conn.execute(
            f"{_SHOWN} where h.reader_id = %s and h.id = any(%s)"
            " order by h.created_at desc, h.id desc",
            (reader_id, ids),
        )
    ).fetchall()


async def create_highlight(
    conn: Connection,
    reader_id: UUID,
    book_id: UUID,
    *,
    highlight_id: UUID,
    passage_id: UUID,
    start: int,
    end: int,
    note: str | None,
    session_id: UUID | None,
) -> dict[str, Any]:
    passage = await (
        await conn.execute(
            "select content from passages where id = %s and book_id = %s", (passage_id, book_id)
        )
    ).fetchone()
    if passage is None:
        raise not_found("This passage")
    quote = utf16_slice(passage["content"], start, end)
    row = await (
        await conn.execute(
            "insert into highlights (id, reader_id, book_id, passage_id, start_offset, end_offset,"
            f" quote) values (%s, %s, %s, %s, %s, %s, %s) on conflict do nothing"
            f" returning {_COLUMNS}",
            (highlight_id, reader_id, book_id, passage_id, start, end, quote),
        )
    ).fetchone()
    if row is None:
        row = await _get(conn, reader_id, highlight_id, taken=True)
        if (row["passage_id"], row["start_offset"], row["end_offset"]) != (passage_id, start, end):
            raise ApiError(409, "highlight_conflict", "Use a new highlight id.")
    await events.record(
        conn,
        reader_id,
        events.PassageHighlighted(
            highlight_id=highlight_id, quote=quote, start_offset=start, end_offset=end
        ),
        f"highlight:{highlight_id}",
        book_id=book_id,
        passage_id=passage_id,
        session_id=session_id,
    )
    if note:
        return await set_note(conn, reader_id, highlight_id, note, session_id)
    return row


async def set_note(
    conn: Connection, reader_id: UUID, highlight_id: UUID, note: str, session_id: UUID | None
) -> dict[str, Any]:
    before = await _get(conn, reader_id, highlight_id)
    if before["note"] == note:
        return before
    row = await (
        await conn.execute(
            f"update highlights set note = %s, updated_at = now() where id = %s and reader_id = %s"
            f" returning {_COLUMNS}",
            (note, highlight_id, reader_id),
        )
    ).fetchone()
    assert row is not None
    version = hashlib.sha256(f"{before['updated_at'].isoformat()}|{note}".encode()).hexdigest()[:16]
    await events.record(
        conn,
        reader_id,
        events.AnnotationCreated(highlight_id=highlight_id, note=note),
        f"note:{highlight_id}:{version}",
        book_id=row["book_id"],
        passage_id=row["passage_id"],
        session_id=session_id,
    )
    return row


async def delete_highlight(conn: Connection, reader_id: UUID, highlight_id: UUID) -> None:
    """Delete the highlight and the events that hold its words. Deleted means deleted."""
    await writer.lock(conn, reader_id)
    await _get(conn, reader_id, highlight_id)
    await conn.execute(
        "delete from reader_events where reader_id = %s and payload ->> 'highlight_id' = %s"
        " and event_type in ('PASSAGE_HIGHLIGHTED', 'ANNOTATION_CREATED')",
        (reader_id, str(highlight_id)),
    )
    await conn.execute(
        "delete from highlights where id = %s and reader_id = %s", (highlight_id, reader_id)
    )


async def _get(
    conn: Connection, reader_id: UUID, highlight_id: UUID, *, taken: bool = False
) -> dict[str, Any]:
    row = await (
        await conn.execute(
            f"select {_COLUMNS} from highlights where id = %s and reader_id = %s",
            (highlight_id, reader_id),
        )
    ).fetchone()
    if row is None:
        if taken:
            raise ApiError(409, "highlight_conflict", "Use a new highlight id.")
        raise not_found("This highlight")
    return row
