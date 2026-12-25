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
    rows = await (
        await conn.execute(
            "select distinct on (m.id) m.id, e.event_type, coalesce(e.payload ->> 'question',"
            " e.payload ->> 'text', e.payload ->> 'note') as words"
            " from memories m join reader_events e on e.event_id = any(m.event_ids)"
            " where m.reader_id = %s and e.reader_id = m.reader_id and m.id = any(%s)"
            " and coalesce(e.payload ->> 'question', e.payload ->> 'text',"
            "  e.payload ->> 'note') is not null"
            " and e.author = 'reader' order by m.id, e.created_at desc",
            (reader_id, [note["id"] for note in notes]),
        )
    ).fetchall()
    said = {row["id"]: say(row["words"], row["event_type"], language) for row in rows}
    return [note | {"said": said[note["id"]]} for note in notes if note["id"] in said]


def say(words: str, event_type: str, language: str) -> str:
    words = " ".join(words.split()).strip('"“” ')
    if len(words) > MAX_CHARS:
        words = words[:MAX_CHARS].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    kind = "asked" if event_type == "QUESTION_ASKED" else "noted"
    return _FRAMES[kind][language].format(words=words)
