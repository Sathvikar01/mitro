"""Find passages for a question, only up to the reader's place in the book.

Measured on 14 Kannada, Hindi and English questions about Alice (docs/audit.md): the raw
question in full-text search finds the right passage in the top five for none of the Kannada
or Hindi ones; the English translation 7 of 14; translation plus embeddings 10 of 14.
"""

from __future__ import annotations

import asyncio
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID

from serene_reads.ai.sarvam import CallLog, SarvamClient, SarvamError
from serene_reads.db import Connection

MAX_CONTEXT_CHARS = 9000
TOP_PASSAGES = 7
WINDOW = 2  # Neighbours on each side.
_RANK_CONSTANT = 20

_COLUMNS = "p.id, p.seq, p.content, p.kind, c.title as chapter_title"

_LEXICAL = """
with q as (
  select unnest(tsvector_to_array(to_tsvector('english', %(query)s))) as lexeme
), scope as (
  select id, seq, search, char_length(content) as size from passages
  where book_id = %(book)s and seq <= %(limit)s and kind in ('text', 'verse')
), hit as (
  select q.lexeme, s.seq, s.size from q
  join scope s on s.search @@ (quote_literal(q.lexeme) || ':*')::tsquery
), weight as (
  select lexeme, ln(1 + (select count(*) from scope)::numeric / count(*)) as idf
  from hit group by lexeme
)
select hit.seq from hit join weight using (lexeme)
group by hit.seq, hit.size
order by sum(idf) / (1 + ln(greatest(hit.size, 80) / 80.0) * 0.3) desc, hit.seq
limit 25
"""

_SEMANTIC = """
select seq from passages
where book_id = %(book)s and seq <= %(limit)s and kind in ('text', 'verse')
  and embedding is not null
order by embedding operator(extensions.<=>) %(vector)s::extensions.vector
limit 25
"""


@dataclass(frozen=True, slots=True)
class Passage:
    id: UUID
    seq: int
    content: str
    kind: str
    chapter_title: str


@dataclass(frozen=True, slots=True)
class SearchQuery:
    english: str
    vector: list[float] | None


async def prepare_query(
    question: str, language_is_english: bool, sarvam: SarvamClient, log: CallLog
) -> SearchQuery:
    """Normalise the question for an English book. Either half may fail without stopping it."""

    async def english() -> str:
        if language_is_english:
            return question
        try:
            return await sarvam.to_english(question, log)
        except SarvamError:
            return question

    text, embedding = await asyncio.gather(english(), _vector(question, sarvam, log))
    return SearchQuery(text, embedding)


async def for_notes(
    query: SearchQuery, question: str, sarvam: SarvamClient, log: CallLog
) -> SearchQuery:
    """The query for the English texts of the memories. One limit on the similarity works for each
    language only when the question is in English too."""
    if query.english == question:
        return query
    return replace(query, vector=await _vector(query.english, sarvam, log) or query.vector)


async def _vector(question: str, sarvam: SarvamClient, log: CallLog) -> list[float] | None:
    try:
        return (await sarvam.embed([f"task: search result | query: {question}"], log))[0]
    except SarvamError:
        return None


def is_english(text: str) -> bool:
    letters = [c for c in text if c.isalpha() or 0x900 <= ord(c) <= 0xDFF]
    return bool(letters) and all(ord(c) < 0x250 for c in letters)


async def search(
    conn: Connection, book_id: UUID, limit_seq: int, query: SearchQuery
) -> list[Passage]:
    params: dict[str, Any] = {"book": book_id, "limit": limit_seq, "query": query.english}
    rankings = [await (await conn.execute(_LEXICAL, params)).fetchall()]
    if query.vector:
        params["vector"] = "[" + ",".join(f"{x:.6f}" for x in query.vector) + "]"
        rankings.append(await (await conn.execute(_SEMANTIC, params)).fetchall())
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, row in enumerate(ranking):
            scores[row["seq"]] += 1 / (_RANK_CONSTANT + rank)
    best = sorted(scores, key=lambda seq: -scores[seq])[:TOP_PASSAGES]
    # Neighbours give a short line of dialogue its meaning. They obey the same limit.
    steps = [step * side for step in range(1, WINDOW + 1) for side in (-1, 1)]
    wanted = best + [seq + step for step in steps for seq in best]
    return await load(conn, book_id, wanted, limit_seq=limit_seq)


async def load(
    conn: Connection,
    book_id: UUID,
    seqs: list[int],
    *,
    limit_seq: int,
    always: frozenset[int] = frozenset(),
) -> list[Passage]:
    """Load passages by priority until the context is full, then return them in book order.

    `always` holds passages that the reader selected. They are on the reader's screen, so they
    are allowed even past the saved place. Nothing else is.
    """
    allowed = [s for s in dict.fromkeys(seqs) if s in always or 1 <= s <= limit_seq]
    rows = await (
        await conn.execute(
            f"select {_COLUMNS} from passages p join chapters c on c.id = p.chapter_id"
            " where p.book_id = %s and p.seq = any(%s)",
            (book_id, allowed),
        )
    ).fetchall()
    by_seq = {row["seq"]: Passage(**row) for row in rows}
    chosen: list[Passage] = []
    used = 0
    for seq in allowed:
        passage = by_seq.get(seq)
        if passage is None or passage.kind == "break":
            continue
        if chosen and used + len(passage.content) > MAX_CONTEXT_CHARS:
            continue
        used += len(passage.content)
        chosen.append(passage)
    return sorted(chosen, key=lambda p: p.seq)


async def not_in_book(
    conn: Connection, book_id: UUID, limit_seq: int, names: list[str]
) -> list[str]:
    """The names that the read part of the book does not have."""
    rows = await (
        await conn.execute(
            "select n.name from unnest(%s::text[]) as n(name)"
            " where not exists (select 1 from passages p where p.book_id = %s and p.seq <= %s"
            "   and position(lower(n.name) in lower(p.content)) > 0)",
            (names, book_id, limit_seq),
        )
    ).fetchall()
    return [row["name"] for row in rows]


async def leaked_names(
    conn: Connection,
    book_id: UUID,
    limit_seq: int,
    names: list[str],
    known: str,
    openers: Sequence[str] = (),
) -> list[str]:
    """Names that the book uses only after the reader's place, so the reader cannot know them.

    `openers` start a sentence, so they can be ordinary words: "You". Such a word is not a name
    when the book also writes it in lower case.
    """
    ordinary = [word for word in openers if word not in names]
    names = [*names, *ordinary]
    # Whole words only: "Ada" must not match "adapt". A name starts with a capital letter.
    clean = {re.sub(r"[^\w' -]", " ", name).strip() for name in names}
    unknown = [
        n
        for n in clean
        if re.search(r"\b[A-Z]", n) and not re.search(rf"\b{re.escape(n)}\b", known, re.IGNORECASE)
    ]
    if not unknown:
        return []
    rows = await (
        await conn.execute(
            "select n.name from unnest(%s::text[]) as n(name)"
            " where not exists (select 1 from passages p where p.book_id = %s and p.seq <= %s"
            "   and p.content ~* ('\\m' || n.name || '\\M'))"
            " and exists (select 1 from passages p where p.book_id = %s and p.seq > %s"
            "   and p.content ~ ('\\m' || n.name || '\\M'))"
            " and not (n.name = any(%s) and exists (select 1 from passages p"
            "   where p.book_id = %s and p.content ~ ('\\m' || lower(n.name) || '\\M')))",
            (unknown, book_id, limit_seq, book_id, limit_seq, ordinary, book_id),
        )
    ).fetchall()
    return [row["name"] for row in rows]
