"""Find passages for a question, only up to the reader's place in the book.

Measured on 14 Kannada, Hindi and English questions about Alice (docs/audit.md): the raw
question in full-text search finds the right passage in the top five for none of the Kannada
or Hindi ones; the English translation 7 of 14; translation plus embeddings 10 of 14.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID

from mitro.ai.sarvam import CallLog, SarvamClient, SarvamError
from mitro.ai.validation import APOSTROPHES, one_apostrophe
from mitro.db import Connection

MAX_CONTEXT_CHARS = 9000
TOP_PASSAGES = 7
WINDOW = 2  # Neighbours on each side.
MOST_PLACES = 2  # Of each book in a comparison.
RECENT = (
    60  # The last passages with text, when a search finds nothing. `MAX_CONTEXT_CHARS` cuts them.
)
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

_RECENT = """
select seq from passages
where book_id = %(book)s and seq <= %(limit)s and kind in ('text', 'verse')
order by seq desc limit %(most)s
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
    english_vector: list[float] | None = None


class Asked:
    """The words of one request, ready for a search in an English book.

    Translation is the largest cost of a question, and it is paid for each character. So one
    request translates the question at most once, and never translates English words of the book.
    Either service may fail: the search then has less to work with, and does not wait for it again.
    """

    def __init__(self, sarvam: SarvamClient, log: CallLog, question: str, selected: str) -> None:
        self._sarvam, self._log = sarvam, log
        self._question, self._selected = question, selected
        self._english: dict[str, str] = {}
        self._queries: dict[str, SearchQuery] = {}

    async def alone(self) -> SearchQuery:
        """The question without the selected words."""
        return await self._query([self._question])

    async def with_selected(self) -> SearchQuery:
        return await self._query([self._question, self._selected])

    async def only_selected(self) -> SearchQuery:
        return await self._query([self._selected])

    async def _query(self, parts: list[str]) -> SearchQuery:
        text = "\n".join(parts)
        if text not in self._queries:
            english = "\n".join([await self.english(part) for part in parts])
            # Two vectors in one call: the service limits the calls for the whole project.
            texts = [text] if english == text else [text, english]
            try:
                found = await self._sarvam.embed(
                    [f"task: search result | query: {t}" for t in texts], self._log
                )
                self._queries[text] = SearchQuery(english, found[0], found[-1])
            except SarvamError:
                self._queries[text] = SearchQuery(english, None)
        return self._queries[text]

    async def english(self, text: str) -> str:
        if not text or is_english(text):
            return text
        if text not in self._english:
            try:
                self._english[text] = await self._sarvam.to_english(text, self._log)
            except SarvamError:
                self._english[text] = text
        return self._english[text]


def for_notes(query: SearchQuery) -> SearchQuery:
    """The query for the English texts of the memories. One limit on the similarity works for each
    language only when the question is in English too."""
    return replace(query, vector=query.english_vector)


def is_english(text: str) -> bool:
    letters = [c for c in text if c.isalpha() or 0x900 <= ord(c) <= 0xDFF]
    return bool(letters) and all(ord(c) < 0x250 for c in letters)


async def search(
    conn: Connection, book_id: UUID, limit_seq: int, query: SearchQuery
) -> list[Passage]:
    """The passages for the question. An empty list means that the reader has read no text."""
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
    if not best:
        # The words do not match, and the vectors or the translation failed. Most questions are
        # about the last pages, so the answer can still come from the book.
        recent = await (await conn.execute(_RECENT, {**params, "most": RECENT})).fetchall()
        wanted = [row["seq"] for row in recent]
    return await load(conn, book_id, wanted, limit_seq=limit_seq)


async def places(
    conn: Connection, book_id: UUID, limit_seq: int, english: str, vector: list[float] | None
) -> list[Passage]:
    """The few passages that share a word with the question, best first, without their neighbours.

    The meaning only helps to rank them. It always finds something, so alone it proves nothing.
    """
    params: dict[str, Any] = {"book": book_id, "limit": limit_seq, "query": english}
    lexical = [r["seq"] for r in await (await conn.execute(_LEXICAL, params)).fetchall()]
    if not lexical:
        return []
    near: list[int] = []
    if vector:
        params["vector"] = "[" + ",".join(f"{x:.6f}" for x in vector) + "]"
        near = [r["seq"] for r in await (await conn.execute(_SEMANTIC, params)).fetchall()]

    def score(seq: int) -> float:
        ranks = [ranking.index(seq) for ranking in (lexical, near) if seq in ranking]
        return sum(1 / (_RANK_CONSTANT + rank) for rank in ranks)

    best = sorted(lexical, key=lambda seq: -score(seq))[:MOST_PLACES]
    found = {p.seq: p for p in await load(conn, book_id, best, limit_seq=limit_seq)}
    return [found[seq] for seq in best if seq in found]


async def load(
    conn: Connection,
    book_id: UUID,
    seqs: list[int],
    *,
    limit_seq: int,
    selected: Mapping[int, str] | None = None,
) -> list[Passage]:
    """Load passages by priority until the context is full, then return them in book order.

    `selected` holds the words that the reader selected in a passage. They are allowed even past the
    saved place, but nothing else is: such a passage comes back with those words only. So the
    prompt, the quotations and the check of the names never see the sentence after them.
    """
    selected = selected or {}
    allowed = [s for s in dict.fromkeys(seqs) if s in selected or 1 <= s <= limit_seq]
    rows = await (
        await conn.execute(
            f"select {_COLUMNS} from passages p join chapters c on c.id = p.chapter_id"
            " where p.book_id = %s and p.seq = any(%s)",
            (book_id, allowed),
        )
    ).fetchall()
    by_seq = {row["seq"]: Passage(**row) for row in rows}
    for seq in by_seq.keys() & selected.keys():
        if seq > limit_seq:
            by_seq[seq] = replace(by_seq[seq], content=selected[seq])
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

    def pattern(name: str) -> str:
        words = re.escape(one_apostrophe(name)).replace("'", APOSTROPHES)
        # "Sam" is not in "same". A name in an Indian script has its case ending in the same word.
        return rf"(?<!\w){words}(?!\w)" if is_english(name) else words

    rows = await (
        await conn.execute(
            "select n.name from unnest(%s::text[], %s::text[]) as n(name, pattern)"
            " where not exists (select 1 from passages p where p.book_id = %s and p.seq <= %s"
            "   and p.content ~* n.pattern)",
            (names, [pattern(name) for name in names], book_id, limit_seq),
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
    ordinary = [_plain_name(word) for word in openers if word not in names]
    clean = {_plain_name(name) for name in names} | set(ordinary)
    known = one_apostrophe(known)
    # Whole words only: "Ada" must not match "adapt". A name starts with a capital letter.
    unknown = [
        n
        for n in clean
        if any(word[:1].isupper() for word in re.split(r"[' -]", n))
        and not re.search(rf"\b{re.escape(n)}\b", known, re.IGNORECASE)
    ]
    if not unknown:
        return []
    rows = await (
        await conn.execute(
            "select n.name from (select name, replace(name, chr(39), %s) as printed"
            "   from unnest(%s::text[]) as u(name)) as n"
            " where not exists (select 1 from passages p where p.book_id = %s and p.seq <= %s"
            "   and p.content ~* ('\\m' || n.printed || '\\M'))"
            " and exists (select 1 from passages p where p.book_id = %s and p.seq > %s"
            "   and p.content ~ ('\\m' || n.printed || '\\M'))"
            " and not (n.name = any(%s) and exists (select 1 from passages p"
            "   where p.book_id = %s and p.content ~ ('\\m' || lower(n.printed) || '\\M')))",
            (APOSTROPHES, unknown, book_id, limit_seq, book_id, limit_seq, ordinary, book_id),
        )
    ).fetchall()
    return [row["name"] for row in rows]


def _plain_name(name: str) -> str:
    """Only the letters of the name: ‘Meera’ and "Meera’s" are "Meera", and O’Brien is "O'Brien"."""
    letters = re.sub(r"[^\w' -]", " ", one_apostrophe(unicodedata.normalize("NFC", name)))
    return re.sub(r"'s?$", "", letters.strip(" '"))
