"""Read memories: a few for one answer, all of them for the Memory page. Nothing is written here.

Every query runs as the reader, so row level security applies. The filters on status, book and
place are fixed rules. Relevance only decides the order and what is left out.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from serene_reads.ai.retrieval import SearchQuery
from serene_reads.ai.sarvam import CallLog, SarvamClient, SarvamError
from serene_reads.db import Connection
from serene_reads.memory.gate import Kind, Memory

MAX_MEMORIES = 5
MAX_PREFERENCES = 3
MAX_CHARS = 900
# Chosen on 32 development questions with 38 memories (docs/architecture.md): finds 22 of 32 with 15
# wrong extras. Two sentences about the same person reach 0.76 with nothing else in common.
RELEVANT = 0.72  # When the question and the memory share a word.
ALONE = 0.78  # When they share none.
SHARED_WORD = 0.06  # Each word that both have, at most three.
CLOSE = 0.03  # A memory this far behind the best one is about something else.

LANGUAGE_MEMORY = {
    "en": "Chose answers in English.",
    "kn": "Chose answers in Kannada.",
    "hi": "Chose answers in Hindi.",
}

# "What did I ask about the caterpillar?" The question is in English or translated here.
_ABOUT_READER = re.compile(
    r"\b(?:did|have|had|was) i\b"
    r"|\bi (?:said|asked|thought|wrote|noted|mentioned|told you)\b"
    r"|\bmy (?:earlier|previous|last|old|own) (?:question|note|thought|reflection|idea)s?\b"
    r"|\b(?:do you )?remember (?:what|that|when|my|me)\b",
    re.IGNORECASE,
)

_STATED = """(m.kind = 'preference' or exists (select 1 from reader_events e
  where e.event_id = any(m.event_ids) and e.event_type = 'MEMORY_CORRECTED')) as stated,
  (select max(e.created_at) from reader_events e
  where e.event_id = any(m.event_ids) and e.event_type = 'MEMORY_CORRECTED') as corrected_at"""


@dataclass(frozen=True, slots=True)
class Recalled:
    id: UUID
    kind: Kind
    text: str


def is_about_reader(english: str) -> bool:
    """Whether a question asks for the reader's own earlier words, and not for the book."""
    return bool(_ABOUT_READER.search(english))


async def embed_texts(sarvam: SarvamClient, log: CallLog, texts: list[str]) -> list[str | None]:
    """Vectors for memory texts. Without them, a memory is still found by its words."""
    if not any(texts):
        return [None] * len(texts)
    try:
        vectors = await sarvam.embed([f"title: none | text: {t or '-'}" for t in texts], log)
    except SarvamError:
        return [None] * len(texts)
    return [as_vector(v) if t else None for t, v in zip(texts, vectors, strict=True)]


def as_vector(values: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in values) + "]"


async def open_memories(
    conn: Connection, reader_id: UUID, book_id: UUID | None, limit: int = 30
) -> list[Memory]:
    """The active memories that new events of this book can change."""
    rows = await (
        await conn.execute(
            f"select m.id, m.kind, m.text, m.status, m.event_ids, m.updated_at, {_STATED}"
            " from memories m where m.reader_id = %s and m.status = 'active'"
            " and (m.book_id is null or m.book_id = %s) and m.text <> all(%s)"
            " order by m.updated_at desc limit %s",
            (reader_id, book_id, list(LANGUAGE_MEMORY.values()), limit),
        )
    ).fetchall()
    return [Memory(**row) for row in rows]


async def nearest(conn: Connection, reader_id: UUID, text: str, vector: str | None) -> list[Memory]:
    """The memories closest to a text, with every status, also the closed ones."""
    rows = await (
        await conn.execute(
            f"select m.id, m.kind, m.text, m.status, m.event_ids, m.updated_at, {_STATED},"
            " 1 - (m.embedding operator(extensions.<=>) %(vector)s::extensions.vector)"
            "   as similarity"
            " from memories m where m.reader_id = %(reader)s"
            " order by (lower(m.text) = lower(%(text)s)) desc, similarity desc nulls last"
            " limit 40",
            {"reader": reader_id, "text": text, "vector": vector},
        )
    ).fetchall()
    return [Memory(**row) for row in rows]


async def has_any(conn: Connection, reader_id: UUID, book_id: UUID) -> bool:
    row = await (
        await conn.execute(
            "select exists (select 1 from memories where reader_id = %s and status = 'active'"
            " and (book_id is null or book_id = %s) and text <> all(%s)) as found",
            (reader_id, book_id, list(LANGUAGE_MEMORY.values())),
        )
    ).fetchone()
    return bool(row and row["found"])


async def recall(
    conn: Connection,
    reader_id: UUID,
    book_id: UUID,
    limit_seq: int,
    query: SearchQuery,
) -> list[Recalled]:
    """The few memories that belong to this question.

    Preferences apply to every answer. Other memories must be about this book, must be close to
    the question, and must not come from a page after the reader's place. Only the closest one
    and those near it are used. When the reader asks what they said before, no limit applies, also
    not the one on the place: their own words cannot spoil the book.
    """
    about_reader = is_about_reader(query.english)
    rows = await (
        await conn.execute(
            """
            select m.id, m.kind, m.text,
              1 - (m.embedding operator(extensions.<=>) %(vector)s::extensions.vector)
                as similarity,
              (select count(*) from (
                select unnest(tsvector_to_array(to_tsvector('english', m.text)))
                intersect
                select unnest(tsvector_to_array(to_tsvector('english', %(english)s)))
                except  -- "Alice" is in most questions about Alice, so it says nothing.
                select unnest(tsvector_to_array(to_tsvector('english', b.title)))
                from books b where b.id = %(book)s
              ) as shared) as shared
            from memories m
            where m.reader_id = %(reader)s and m.status = 'active'
              and (m.book_id is null or m.book_id = %(book)s)
              and m.text <> all(%(language)s)
              and (%(own_words)s or not exists (
                select 1 from reader_events e join passages p on p.id = e.passage_id
                where e.event_id = any(m.event_ids) and p.book_id = %(book)s
                  and p.seq > %(limit)s))
            order by m.updated_at desc limit 500
            """,
            {
                "reader": reader_id,
                "book": book_id,
                "limit": limit_seq,
                "own_words": about_reader,
                "english": query.english,
                "vector": as_vector(query.vector) if query.vector else None,
                "language": list(LANGUAGE_MEMORY.values()),
            },
        )
    ).fetchall()

    def score(row: dict[str, Any]) -> float:
        return (row["similarity"] or 0.0) + SHARED_WORD * min(row["shared"], 3)

    # The sort is stable, so the newer one of two equal memories comes first.
    ranked = sorted(rows, key=score, reverse=True)
    preferences = [r for r in ranked if r["kind"] == "preference"][:MAX_PREFERENCES]

    def fits(row: dict[str, Any]) -> bool:
        if row["similarity"] is None:
            return row["shared"] >= 2
        return score(row) >= (RELEVANT if row["shared"] else ALONE)

    related = [r for r in ranked if r["kind"] != "preference" and (about_reader or fits(r))]
    if related and not about_reader:
        best = score(related[0])
        related = [r for r in related if score(r) >= best - CLOSE]
    chosen: list[Recalled] = []
    used = 0
    for row in [*preferences, *related]:
        if len(chosen) == MAX_MEMORIES:
            break
        if used + len(row["text"]) <= MAX_CHARS:
            used += len(row["text"])
            chosen.append(Recalled(row["id"], row["kind"], row["text"]))
    return chosen


async def notes_of(conn: Connection, reader_id: UUID, explanation_id: UUID) -> list[dict[str, Any]]:
    """The memories behind one answer. A memory that was corrected or taken back is not shown."""
    return await (
        await conn.execute(
            "select m.id as memory_id, m.kind, m.text, n.note from memory_notes n"
            " join memories m on m.id = n.memory_id"
            " where n.explanation_event_id = %s and n.reader_id = %s and m.status = 'active'"
            " order by n.note is null, m.kind, m.id",
            (explanation_id, reader_id),
        )
    ).fetchall()


async def list_memories(conn: Connection, reader_id: UUID) -> list[dict[str, Any]]:
    """Every memory with the events that prove it, newest first."""
    return await (
        await conn.execute(
            """
            select m.id, m.kind, m.text, m.status, m.book_id, b.title as book_title,
              m.supersedes_id, m.created_at, m.updated_at,
              (select coalesce(jsonb_agg(jsonb_build_object(
                  'event_id', e.event_id, 'type', e.event_type, 'created_at', e.created_at,
                  'words', case when e.payload ->> 'preference' = 'answer_language' then null
                    else coalesce(e.payload ->> 'question', e.payload ->> 'text',
                      e.payload ->> 'note', e.payload ->> 'value') end,
                  'about', coalesce(e.payload ->> 'selection', h.quote, e.payload ->> 'quote'),
                  'book_id', e.book_id, 'book_title', eb.title, 'seq', p.seq,
                  'chapter_title', c.title) order by e.created_at), '[]'::jsonb)
                from reader_events e
                left join books eb on eb.id = e.book_id
                left join passages p on p.id = e.passage_id
                left join chapters c on c.id = p.chapter_id
                left join highlights h on h.id::text = e.payload ->> 'highlight_id'
                where e.event_id = any(m.event_ids)) as evidence
            from memories m left join books b on b.id = m.book_id
            where m.reader_id = %s
            order by m.updated_at desc, m.id limit 500
            """,
            (reader_id,),
        )
    ).fetchall()
