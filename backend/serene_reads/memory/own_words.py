"""What the reader said, in the reader's own words. No model writes or sees them here.

A sentence that a model writes about a reader can be wrong: a translation made a grandfather into a
grandmother. The saved words of the reader cannot.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from serene_reads.db import Connection

MAX_CHARS = 150
VAGUE = 40  # "What does this mean?" says little without the words that the reader selected.

_FRAMES = {
    "asked": {
        "en": "You asked: “{words}”",
        "kn": "ನೀವು ಕೇಳಿದ ಪ್ರಶ್ನೆ: “{words}”",
        "hi": "आपका सवाल था: “{words}”",
    },
    "noted": {
        "en": "You noted: “{words}”",
        "kn": "ನೀವು ಬರೆದ ಮಾತು: “{words}”",
        "hi": "आपने लिखा था: “{words}”",
    },
}


async def with_own_words(
    conn: Connection, reader_id: UUID, notes: Sequence[dict[str, Any]], language: str
) -> list[dict[str, Any]]:
    """Add `said`, a full sentence for the reader. A memory without such words is left out."""
    own = await load(conn, reader_id, [note["id"] for note in notes])
    return [
        note | {"said": say(row["words"], row["event_type"], language, row["about"])}
        for note in notes
        if (row := own.get(note["id"]))
    ]


async def load(conn: Connection, reader_id: UUID, ids: list[UUID]) -> dict[UUID, dict[str, Any]]:
    """The newest words of the reader behind each memory, and what they were about."""
    rows = await (
        await conn.execute(
            "select distinct on (m.id) m.id, e.event_type, coalesce(e.payload ->> 'question',"
            "  e.payload ->> 'text', e.payload ->> 'note', e.payload ->> 'value') as words,"
            " coalesce(e.payload ->> 'selection', e.payload ->> 'quote') as about"
            " from memories m join reader_events e on e.event_id = any(m.event_ids)"
            " where m.reader_id = %s and e.reader_id = m.reader_id and m.id = any(%s)"
            " and coalesce(e.payload ->> 'question', e.payload ->> 'text',"
            "  e.payload ->> 'note', e.payload ->> 'value') is not null"
            " and e.author = 'reader' order by m.id, e.created_at desc",
            (reader_id, ids),
        )
    ).fetchall()
    return {row["id"]: row for row in rows}


def say(words: str, event_type: str, language: str, about: str | None = None) -> str:
    """`about` is the passage text that the reader had selected."""
    words = _cut(words, MAX_CHARS)
    kind = "asked" if event_type == "QUESTION_ASKED" else "noted"
    said = _FRAMES[kind][language].format(words=words)
    return f"{said} (“{_cut(about, 60)}”)" if about and len(words) <= VAGUE else said


def _cut(text: str, most: int) -> str:
    text = " ".join(text.split()).strip('"“” ')
    if len(text) > most:
        text = text[:most].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return text
