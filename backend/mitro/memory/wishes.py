"""Where a wish about the answers counts: in this session, in this book, or in every book.

A wish for a session stays an event. No run reads it, so it never becomes a memory, and it ends with
the session. A wish for a book is a memory with that book, and one for every book has none. The
narrower one goes first, and it never closes the broader one. So the broader one is there again when
the narrower one ends.
"""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from mitro import events
from mitro.db import Connection
from mitro.errors import ApiError
from mitro.memory.gate import MAX_PREFERENCE
from mitro.memory.writer import refuse_orders

Scope = Literal["session", "book", "all"]
ORDER: tuple[Scope, ...] = ("session", "book", "all")
MOST = 3  # Of one session. A newer one takes the place of the oldest.


async def check_scope(
    conn: Connection,
    reader_id: UUID,
    statement: events.PreferenceStated,
    book_id: UUID | None,
    session_id: UUID | None,
) -> None:
    """The place where a wish counts must exist. No run checks the words of a session later."""
    if statement.preference == "answer_language" or book_id is None:
        raise ApiError(422, "bad_scope", "Choose where this counts.")
    if statement.scope != "session":
        return
    row = await (
        await conn.execute(
            "select 1 from reading_sessions where id = %s and reader_id = %s and book_id = %s"
            " and ended_at is null and not without_memory",
            (session_id, reader_id, book_id),
        )
    ).fetchone()
    if row is None:
        raise ApiError(409, "session_ended", "This reading session has ended. Open the book again.")
    refuse_orders(statement.value)


async def of_session(
    conn: Connection, reader_id: UUID, session_id: UUID | None
) -> list[dict[str, Any]]:
    """The wishes of an open session, newest first."""
    if session_id is None:
        return []
    rows = await (
        await conn.execute(
            "select e.event_id, e.payload ->> 'value' as text, e.created_at from reader_events e"
            " join reading_sessions s on s.id = e.session_id"
            " where e.reader_id = %s and s.id = %s and s.ended_at is null"
            " and e.event_type = 'PREFERENCE_STATED' and e.payload ->> 'scope' = 'session'"
            " and not e.without_memory order by e.created_at desc limit %s",
            (reader_id, session_id, MOST),
        )
    ).fetchall()
    return [{**row, "text": " ".join(row["text"].split())[:MAX_PREFERENCE]} for row in rows]
