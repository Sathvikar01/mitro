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

MAX_PREFERENCES = 3
MAX_CHARS = 900
# The closest notes, from which the answer call chooses. On the development set, 6 held the right
# note in 43 of 43 cases. With 10, the model chose more wrong notes: 4 of 46 questions, not 1.
MAX_CANDIDATES = 6
# Below this cosine a note is not a candidate. The limit cannot choose a note. It only removes the
# far ones: on two development sets it kept 87 of 91 useful notes and removed 348 of 1057 notes,
# with no large difference between the languages (docs/phase-6-1-1-report.md).
MIN_SIMILARITY = 0.63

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
    wish: bool = False  # About the form of the answers, so it applies to each of them.
    said: str | None = None  # The reader's own words, ready to be shown.
    words: str = ""  # The same words without a frame, and the words of the book they are about.
    about: str | None = None


# "Explain with an example" shapes every answer. "The Mouse is my favourite" is a taste: it belongs
# only to a question about the Mouse, like every other memory.
_WISH = re.compile(
    r"\b(?:answer|expla\w+|example|sentence|spoil\w*|bullet|summar\w+|translat\w+|meaning|simple"
    r"|simply|short|shorter|brief|briefly|detail\w*|compar\w+|kannada|hindi|english"
    r"|(?:tell|show|give|teach|remind|ask) me)s?\b"
    r"|ಉತ್ತರ|ವಿವರ|ಉದಾಹರಣೆ|ಅರ್ಥ|ಕನ್ನಡ|ಇಂಗ್ಲಿಷ್|ಸರಳ|ಚಿಕ್ಕ|ಸಂಕ್ಷಿಪ್ತ|ಹೇಳಿ|ಹೇಳು"
    r"|जवाब|उत्तर|समझा|उदाहरण|मतलब|अर्थ|हिंदी|हिन्दी|अंग्रे|सरल|आसान|छोटे|छोटा"
    r"|संक्षेप|बताइ|बताओ|बताएँ|बताया कर",
    re.IGNORECASE,
)


def is_wish(kind: str, text: str, typed: bool) -> bool:
    """`typed` means that the reader wrote it in the field for wishes."""
    return kind == "preference" and (typed or bool(_WISH.search(text)))


def asks_for_example(text: str) -> bool:
    return bool(re.search(r"example|compar|ಉದಾಹರಣೆ|ಹೋಲಿ|उदाहरण|तुलना", text, re.IGNORECASE))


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
    about_reader: bool = False,
) -> list[Recalled]:
    """The wishes of the reader, then the candidates that are closest to this question.

    Wishes about the answers apply to every answer. A candidate must be about this book and must not
    come from a page after the reader's place. With `about_reader`, the reader asks what they said
    before. Then the place does not matter, because their own words cannot spoil the book, and there
    is no limit on the similarity. Closeness does not mean that a candidate belongs to the question:
    the answer call and `memory/pick.py` decide that.
    """
    rows = await (
        await conn.execute(
            """
            select m.id, m.kind, m.text,
              exists (select 1 from reader_events e where e.event_id = any(m.event_ids)
                and e.event_type = 'PREFERENCE_STATED') as typed,
              m.embedding is null as bare, w.shared,
              1 - (m.embedding operator(extensions.<=>) %(vector)s::extensions.vector) as similarity
            from memories m cross join lateral (
              select cardinality(array(
                select unnest(tsvector_to_array(to_tsvector('english', m.text)))
                intersect
                select unnest(tsvector_to_array(to_tsvector('english', %(english)s))))) as shared) w
            where m.reader_id = %(reader)s and m.status = 'active'
              and (m.book_id is null or m.book_id = %(book)s)
              and m.text <> all(%(language)s)
              and (%(own_words)s or not exists (
                select 1 from reader_events e join passages p on p.id = e.passage_id
                where e.event_id = any(m.event_ids) and p.book_id = %(book)s
                  and p.seq > %(limit)s))
            order by m.embedding operator(extensions.<=>) %(vector)s::extensions.vector nulls last,
              w.shared desc, m.updated_at desc  -- Without vectors, shared words decide.
            limit 500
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
    found = [
        Recalled(r["id"], r["kind"], r["text"], is_wish(r["kind"], r["text"], r["typed"]))
        for r in rows
    ]
    wishes: list[Recalled] = []
    for wish in [m for m in found if m.wish][:MAX_PREFERENCES]:
        if sum(len(m.text) for m in [*wishes, wish]) <= MAX_CHARS:
            wishes.append(wish)
    # Without a vector, on either side, the similarity is not known and the note stays.
    far = {
        r["id"]
        for r in rows
        if not about_reader and r["similarity"] is not None and r["similarity"] < MIN_SIMILARITY
    }
    closest = [m for m in found if not m.wish and m.id not in far][:MAX_CANDIDATES]
    # A correction that was saved without a vector is found by its words.
    worded = {r["id"] for r in rows if r["bare"] and r["shared"] >= 2}
    late = [m for m in found if m.id in worded and not m.wish and m not in closest][:1]
    return [*wishes, *closest[: MAX_CANDIDATES - len(late)], *late]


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
