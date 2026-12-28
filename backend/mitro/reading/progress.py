"""Reading position, the spoiler boundary and reading sessions.

`current_seq` is where the reader is. `furthest_seq` is how far the reader has read, and it is
the limit for every search and answer. Opening a later chapter moves only the first one.
"""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from mitro import events
from mitro.db import Connection
from mitro.errors import ApiError, not_found

Movement = Literal["read", "jump", "marked_read"]

# A "read" step longer than this is treated as a jump: about ten screens of text.
MAX_READ_STEP = 120


async def update_position(
    conn: Connection,
    reader_id: UUID,
    book_id: UUID,
    *,
    passage_id: UUID,
    movement: Movement,
    session_id: UUID | None,
    key: str,
) -> dict[str, Any]:
    progress = await _lock(conn, reader_id, book_id)
    if await events.find(conn, reader_id, f"position:{key}"):
        return progress
    passage = await (
        await conn.execute(
            "select p.seq, b.passage_count from passages p join books b on b.id = p.book_id"
            " where p.id = %s and p.book_id = %s",
            (passage_id, book_id),
        )
    ).fetchone()
    if passage is None:
        raise not_found("This passage")
    seq = passage["seq"]
    furthest = progress["furthest_seq"]
    if movement == "read" and seq - furthest > MAX_READ_STEP:
        movement = "jump"
    if movement != "jump":
        furthest = max(furthest, seq)
    updated = await (
        await conn.execute(
            "update reading_progress set current_passage_id = %s, current_seq = %s,"
            " furthest_seq = %s, updated_at = now(),"
            " completed_at = case when %s >= %s then coalesce(completed_at, now()) end"
            " where reader_id = %s and book_id = %s returning *",
            (passage_id, seq, furthest, furthest, passage["passage_count"], reader_id, book_id),
        )
    ).fetchone()
    if session_id and not await _touch(conn, reader_id, book_id, session_id, seq):
        session_id = None
    await events.record(
        conn,
        reader_id,
        events.PositionUpdated(
            from_seq=progress["current_seq"], to_seq=seq, furthest_seq=furthest, movement=movement
        ),
        f"position:{key}",
        book_id=book_id,
        passage_id=passage_id,
        session_id=session_id,
    )
    assert updated is not None
    return updated


async def _lock(conn: Connection, reader_id: UUID, book_id: UUID) -> dict[str, Any]:
    row = await (
        await conn.execute(
            "select * from reading_progress where reader_id = %s and book_id = %s for update",
            (reader_id, book_id),
        )
    ).fetchone()
    if row is None:
        raise ApiError(409, "not_started", "Open the book first.")
    return row


async def _touch(
    conn: Connection, reader_id: UUID, book_id: UUID, session_id: UUID, seq: int
) -> bool:
    """A closing page sends its last place and the end of the session at once, in any order.

    So a place that arrives late still counts, and an unknown session never refuses a place.
    """
    result = await conn.execute(
        "update reading_sessions set end_seq = %s,"
        " last_activity_at = case when ended_at is null then now() else last_activity_at end"
        " where id = %s and reader_id = %s and book_id = %s",
        (seq, session_id, reader_id, book_id),
    )
    return result.rowcount > 0


async def start_session(
    conn: Connection,
    reader_id: UUID,
    book_id: UUID,
    session_id: UUID,
    *,
    without_memory: bool = False,
) -> dict[str, Any]:
    first = await (
        await conn.execute("select id from passages where book_id = %s and seq = 1", (book_id,))
    ).fetchone()
    if first is None:
        raise not_found("This book")
    await conn.execute(
        "insert into reading_progress (reader_id, book_id, current_passage_id, current_seq,"
        " furthest_seq) values (%s, %s, %s, 1, 1) on conflict do nothing",
        (reader_id, book_id, first["id"]),
    )
    progress = await _lock(conn, reader_id, book_id)
    same = await (
        await conn.execute("select * from reading_sessions where id = %s", (session_id,))
    ).fetchone()
    if same:
        return {"session": same, "progress": progress}
    # A reader has one open session. An older one that never closed ends at its last activity.
    stale = await (
        await conn.execute(
            "select id from reading_sessions where reader_id = %s and ended_at is null for update",
            (reader_id,),
        )
    ).fetchall()
    for row in stale:
        await end_session(conn, reader_id, row["id"], reason="inactive")
    session = await (
        await conn.execute(
            "insert into reading_sessions (id, reader_id, book_id, start_seq, end_seq,"
            " without_memory) values (%s, %s, %s, %s, %s, %s) on conflict do nothing returning *",
            (
                session_id,
                reader_id,
                book_id,
                progress["current_seq"],
                progress["current_seq"],
                without_memory,
            ),
        )
    ).fetchone()
    if session is None:
        raise ApiError(409, "session_conflict", "Use a new session id.")
    await events.record(
        conn,
        reader_id,
        events.SessionStarted(start_seq=progress["current_seq"]),
        f"session:{session_id}:start",
        book_id=book_id,
        passage_id=progress["current_passage_id"],
        session_id=session_id,
    )
    return {"session": session, "progress": progress}


async def end_session(
    conn: Connection, reader_id: UUID, session_id: UUID, *, reason: Literal["closed", "inactive"]
) -> dict[str, Any]:
    ended_at = "now()" if reason == "closed" else "last_activity_at"
    row = await (
        await conn.execute(
            f"update reading_sessions set ended_at = {ended_at}, end_reason = %s"
            " where id = %s and reader_id = %s and ended_at is null returning *",
            (reason, session_id, reader_id),
        )
    ).fetchone()
    if row is None:
        existing = await (
            await conn.execute("select * from reading_sessions where id = %s", (session_id,))
        ).fetchone()
        if existing is None:
            raise not_found("This session")
        return existing
    await events.record(
        conn,
        reader_id,
        events.SessionEnded(
            end_seq=row["end_seq"] or row["start_seq"],
            reason=reason,
            started_at=row["started_at"].isoformat(),
            ended_at=row["ended_at"].isoformat(),
        ),
        f"session:{session_id}:end",
        book_id=row["book_id"],
        session_id=session_id,
    )
    return row
