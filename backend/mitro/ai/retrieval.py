"""Find passages for a question, only up to the reader's place in the book.

Measured on 14 Kannada, Hindi and English questions about Alice (docs/audit.md): the raw
question in full-text search finds the right passage in the top five for none of the Kannada
or Hindi ones; the English translation 7 of 14; translation plus embeddings 10 of 14.
"""

from __future__ import annotations

import asyncio
import re
import time
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID

from mitro.ai import prompts
from mitro.ai.sarvam import CallLog, SarvamClient, SarvamError
from mitro.db import Connection

MAX_CONTEXT_CHARS = 24000
TOP_PASSAGES = 20
WINDOW = 2  # Neighbours on each side.
_RANK_CONSTANT = 20
MAX_NAMES = 60  # Names of the read pages that help to write a question in English.
MAX_QUERY_TOKENS = 300
QUERY_SECONDS = 4.0  # The usual time is 0.3 s.

# A question in English has these words. Latin letters alone show nothing: "Alice yaake attlu?".
_ENGLISH = frozenset(
    "what why who whom whose how does did was were where when which that this these those there and"
    " but of with for from about it its she he her his him they them their you your can could would"
    " should will not because after before into explain tell mean means give gave say said says"
    " think happen happened happens has have had been an describe made make first last right real"
    " only again time thing things word words out off everyone someone going get really own"
    " himself herself itself wasn hadn didn isn doesn"
    " is the to in on a are do i me my at by as be if or so we no".split()
)
_INDIC = re.compile(r"[\u0900-\u0dff]")
_NAME = re.compile(r"(?<=[a-z,;] )[A-Z][a-z’'-]+(?: [A-Z][a-z’'-]+)*")
_names: dict[tuple[UUID, int], list[str]] = {}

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
    english_vector: list[float] | None = None


async def prepare_query(
    question: str, sarvam: SarvamClient, log: CallLog, names: Sequence[str] = (), about: str = ""
) -> SearchQuery:
    """Write the question in English for an English book. Either half may fail without stopping it.

    `about` holds the lines of the book that the reader selected. They are in English already.
    """
    ready = not question or is_english(question)
    text = question if ready else await _in_english(question, sarvam, log, names)
    if about:
        question, text = f"{question}\n{about}".strip(), f"{text}\n{about}".strip()
    # Two vectors in one call: the service limits the calls for the whole project.
    texts = [question] if text == question else [question, text]
    try:
        vectors = await sarvam.embed([f"task: search result | query: {t}" for t in texts], log)
    except SarvamError:
        return SearchQuery(text, None)
    return SearchQuery(text, vectors[0], vectors[-1])


async def _in_english(
    question: str, sarvam: SarvamClient, log: CallLog, names: Sequence[str]
) -> str:
    """The answer model knows the names of the book, so it writes them right. A translation service
    made Diana of Dinah, and "rabbit hole" of the house of the Rabbit."""
    parts = [
        f"<names>{', '.join(names)}</names>",
        f"<question>\n{question.replace('<', '(')}\n</question>",
    ]
    messages = [
        {"role": "system", "content": prompts.load(prompts.QUERY_PROMPT)},
        {"role": "user", "content": "\n".join(parts if names else parts[1:])},
    ]
    started = time.monotonic()
    try:
        async with asyncio.timeout(QUERY_SECONDS):
            reply = await sarvam.chat(
                messages, log, prompt_version=prompts.QUERY_PROMPT, max_tokens=MAX_QUERY_TOKENS
            )
    except SarvamError:
        return question
    except TimeoutError:
        # The stopped call has no row of its own, but the service can charge for it.
        log.add(
            service="chat", model=sarvam.settings.chat_model, prompt_version=prompts.QUERY_PROMPT,
            attempt=1, status="error", error_code="timeout",
            latency_ms=round((time.monotonic() - started) * 1000),
        )  # fmt: skip
        return question
    row = log.rows[-1]
    line = next((x.strip() for x in reply.splitlines() if x.strip()), "")
    if line and not _INDIC.search(line) and len(line) <= 600:
        return line
    row.update(status="invalid_output", error_code="query_not_english")
    return question


async def names_in(conn: Connection, book_id: UUID, limit_seq: int) -> list[str]:
    """The names in the read pages, the most frequent ones first. Never a name of a later page."""
    if (known := _names.get((book_id, limit_seq))) is not None:
        return known
    rows = await (
        await conn.execute(
            "select content from passages where book_id = %s and seq <= %s",
            (book_id, limit_seq),
        )
    ).fetchall()
    text = "\n".join(row["content"] for row in rows)
    ordinary = set(re.findall(r"\b[a-z’'-]+", text))
    found = Counter(_NAME.findall(text)).most_common()
    names = [n for n, times in found if times >= 3 or n.lower() not in ordinary][:MAX_NAMES]
    if len(_names) >= 200:
        _names.clear()
    _names[book_id, limit_seq] = names
    return names


def for_notes(query: SearchQuery) -> SearchQuery:
    """The query for the English texts of the memories. One limit on the similarity works for each
    language only when the question is in English too."""
    return replace(query, vector=query.english_vector)


def is_english(text: str) -> bool:
    """Kannada and Hindi in Latin letters are not English. When in doubt, it is not English: then
    the model only repeats the question."""
    if _INDIC.search(text):
        return False
    words = re.findall(r"[a-z]+", text.lower())
    return sum(w in _ENGLISH for w in words) >= max(1, 0.4 * len(words))


async def search(
    conn: Connection, book_id: UUID, limit_seq: int, query: SearchQuery
) -> list[Passage]:
    params: dict[str, Any] = {"book": book_id, "limit": limit_seq, "query": query.english}
    rankings = [await (await conn.execute(_LEXICAL, params)).fetchall()]
    vectors = [query.vector]
    if query.english_vector != query.vector:
        vectors.append(query.english_vector)
    for vector in filter(None, vectors):
        params["vector"] = "[" + ",".join(f"{x:.6f}" for x in vector) + "]"
        rankings.append(await (await conn.execute(_SEMANTIC, params)).fetchall())
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, row in enumerate(ranking):
            scores[row["seq"]] += 1 / (_RANK_CONSTANT + rank)
    best = sorted(scores, key=lambda seq: -scores[seq])[:TOP_PASSAGES]
    # Neighbours give a short line of dialogue its meaning. They obey the same limit.
    steps = [step * side for step in range(1, WINDOW + 1) for side in (-1, 1)]
    # The place of the reader comes first: without it, a plan looks like the end of the story.
    wanted = [limit_seq, *best, *(seq + step for step in steps for seq in best)]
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
