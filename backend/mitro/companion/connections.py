"""Links between two books that the reader has read in.

A link starts from a human situation (`themes.py`), not from near words or near vectors: those found
passages that only look alike. The model answers one question about each passage alone. It does not
know that a link is wanted, so it cannot stretch one. The code compares the two answers.

What is shown: a sentence of each book, exactly as printed; a fixed text about what they share or
where they differ; and, when it exists, the reader's own note. No word is written by a model.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from typing import Any, Literal, NamedTuple
from uuid import UUID

from mitro.ai.answers import enforce_limits
from mitro.ai.prompts import THEME_CHECK_PROMPT, load
from mitro.ai.sarvam import CallLog, SarvamClient, SarvamError
from mitro.companion.themes import ANY_CUE, BY_NAME, THEMES, in_words, sentences_with
from mitro.db import Connection, Database
from mitro.errors import not_found
from mitro.memory.own_words import with_own_words
from mitro.memory.pick import inert
from mitro.memory.recall import LANGUAGE_MEMORY, is_wish

MIN_READ = 12  # Passages read in a book before it can take part.
PAIRS = 6  # Pairs that one look asks about, each with another situation.
MOST_LINKS = 2  # Links that one look may add. A few good ones are worth more than many.
EACH_PASSAGE = 900  # Characters of one passage.


class Pair(NamedTuple):
    theme: str
    a: dict[str, Any]
    b: dict[str, Any]
    quote_a: str
    quote_b: str


# Every read passage with a cue, in the book that was read last and in the others. `fresh` is false
# for a passage that an earlier look has already seen.
_FOUND = """
with mine as (
  select r.book_id, r.furthest_seq, row_number() over (order by r.updated_at desc) as place
  from reading_progress r where r.reader_id = %(reader)s and r.furthest_seq >= %(least)s
)
select p.id, p.book_id, p.seq, p.content, b.title, mine.place = 1 as latest,
  p.seq > coalesce((%(before)s::jsonb ->> p.book_id::text)::int, 0) as fresh
from mine join passages p on p.book_id = mine.book_id and p.seq <= mine.furthest_seq
join books b on b.id = p.book_id
where p.kind = 'text' and p.content ~* %(cues)s
  and not exists (select 1 from connections c where c.reader_id = %(reader)s
    and p.id in (c.passage_a, c.passage_b))
"""

_NEAREST = """
select n.a, n.b, coalesce(1 - (a.embedding operator(extensions.<=>) b.embedding), 0) as score
from unnest(%s::uuid[], %s::uuid[]) as n(a, b)
join passages a on a.id = n.a join passages b on b.id = n.b
"""

_LIST = """
select k.id, k.note, k.memory_id, k.language, k.created_at,
  case when k.prompt_version = %s then k.idea end as explanation,
  jsonb_build_object('book_id', a.book_id, 'book_title', ba.title, 'chapter_title', ca.title,
    'seq', a.seq, 'quote', k.quote_a) as a,
  jsonb_build_object('book_id', b.book_id, 'book_title', bb.title, 'chapter_title', cb.title,
    'seq', b.seq, 'quote', k.quote_b) as b
from connections k
join passages a on a.id = k.passage_a join books ba on ba.id = a.book_id
join chapters ca on ca.id = a.chapter_id
join passages b on b.id = k.passage_b join books bb on bb.id = b.book_id
join chapters cb on cb.id = b.chapter_id
where k.reader_id = %s and k.status = 'active' order by k.created_at desc limit %s
"""

Outcome = Literal["found", "none", "idle"]


async def list_connections(
    conn: Connection, reader_id: UUID, most: int = 50
) -> list[dict[str, Any]]:
    return await (await conn.execute(_LIST, (THEME_CHECK_PROMPT, reader_id, most))).fetchall()


async def dismiss(conn: Connection, reader_id: UUID, connection_id: UUID) -> None:
    """The row stays, so that the same passages are never offered again."""
    done = await conn.execute(
        "update connections set status = 'dismissed' where id = %s and reader_id = %s",
        (connection_id, reader_id),
    )
    if done.rowcount == 0:
        raise not_found("This connection")


async def refresh(db: Database, sarvam: SarvamClient, reader_id: UUID) -> Outcome:
    """Look for new links. Paid at most once in 20 hours, and only for passages read since then."""
    async with db.reader_tx(reader_id) as conn:
        found = await (
            await conn.execute(
                "select count(*) as books, string_agg(book_id || ':' || furthest_seq, ','"
                " order by book_id) as state, (select c.state from connection_checks c"
                " where c.reader_id = %s) as before from reading_progress"
                " where reader_id = %s and furthest_seq >= %s",
                (reader_id, reader_id, MIN_READ),
            )
        ).fetchone()
        assert found is not None
        if found["books"] < 2:
            return "idle"
        # The row is the claim: a second request at the same time changes nothing and stops.
        claim = await conn.execute(
            "insert into connection_checks as c (reader_id, state) values (%s, %s)"
            " on conflict (reader_id) do update set state = excluded.state, checked_at = now()"
            " where c.state <> excluded.state and c.checked_at < now() - interval '20 hours'"
            " returning 1",
            (reader_id, found["state"]),
        )
        if await claim.fetchone() is None:
            return "idle"
        pairs = await _candidates(conn, reader_id, _places(found["before"]))
        if not pairs:
            return "none"
        profile = await (
            await conn.execute("select answer_language from profiles where id = %s", (reader_id,))
        ).fetchone()
        assert profile is not None
        language = profile["answer_language"]
        log = CallLog()
        await enforce_limits(conn, reader_id, sarvam)

    try:
        raw = await sarvam.chat(
            [
                {"role": "system", "content": load(THEME_CHECK_PROMPT)},
                {"role": "user", "content": _questions(pairs)},
            ],
            log,
            prompt_version=THEME_CHECK_PROMPT,
            max_tokens=500,
        )
    except SarvamError:
        async with db.reader_tx(reader_id) as conn:  # Not looked at, so the next visit may try.
            if found["before"] is None:
                await conn.execute(
                    "delete from connection_checks where reader_id = %s", (reader_id,)
                )
            else:
                await conn.execute(
                    "update connection_checks set state = %s,"
                    " checked_at = now() - interval '1 day' where reader_id = %s",
                    (found["before"], reader_id),
                )
        return "none"
    finally:
        async with db.reader_tx(reader_id) as conn:
            await log.save(conn, reader_id)

    added = 0
    async with db.reader_tx(reader_id) as conn:
        for pair, idea in confirmed(pairs, raw)[:MOST_LINKS]:
            note = await _memory(conn, reader_id, pair, language)
            link = {
                "passage_a": pair.a["id"],
                "passage_b": pair.b["id"],
                "quote_a": pair.quote_a,
                "quote_b": pair.quote_b,
                "idea": idea,
                "note": note["said"] if note else None,
                "memory_id": note["id"] if note else None,
            }
            # The database refuses a memory that was corrected or deleted in the meantime.
            for some in (link, link | {"memory_id": None, "note": None}):
                saved = await conn.execute(
                    f"insert into connections (reader_id, prompt_version, language,"
                    f" {', '.join(some)}) values (%s, %s, %s, {', '.join(['%s'] * len(some))})"
                    " on conflict do nothing",
                    [reader_id, THEME_CHECK_PROMPT, language, *some.values()],
                )
                if saved.rowcount:
                    added += 1
                    break
    return "found" if added else "none"


def _places(state: str | None) -> dict[str, int]:
    """How far each book was read at the last look."""
    parts = (part.split(":") for part in (state or "").split(",") if part.count(":") == 1)
    return {book: int(seq) for book, seq in parts if seq.isdigit()}


async def _candidates(conn: Connection, reader_id: UUID, before: dict[str, int]) -> list[Pair]:
    rows = await (
        await conn.execute(
            _FOUND,
            {
                "reader": reader_id,
                "least": MIN_READ,
                "before": json.dumps(before),
                "cues": ANY_CUE,
            },
        )
    ).fetchall()
    used = await (
        await conn.execute(
            "select a.book_id as one, b.book_id as two, k.idea from connections k"
            " join passages a on a.id = k.passage_a join passages b on b.id = k.passage_b"
            " where k.reader_id = %s and k.prompt_version = %s",
            (reader_id, THEME_CHECK_PROMPT),
        )
    ).fetchall()
    pairs = [
        pair
        for pair in same_situation(rows)
        # One link for a situation and two books, also when the reader removed it.
        if not any(
            {row["one"], row["two"]} == {pair.a["book_id"], pair.b["book_id"]}
            and BY_NAME[pair.theme].shared in row["idea"]
            for row in used
        )
    ]
    if not pairs:
        return []
    near = await (
        await conn.execute(_NEAREST, ([p.a["id"] for p in pairs], [p.b["id"] for p in pairs]))
    ).fetchall()
    return best(pairs, {(row["a"], row["b"]): row["score"] for row in near})


def same_situation(rows: list[dict[str, Any]]) -> list[Pair]:
    """Every pair of sentences with a cue of the same situation. One side was read last, the two
    books differ, and at least one side is new since the last look."""
    seen = [(row, sentences_with(row["content"][:EACH_PASSAGE])) for row in rows]
    return [
        Pair(theme, a, b, said_a[theme], said_b[theme])
        for a, said_a in seen
        if a["latest"]
        for b, said_b in seen
        if not b["latest"] and b["title"] != a["title"] and (a["fresh"] or b["fresh"])
        for theme in BY_NAME
        if theme in said_a and theme in said_b and _bare(said_a[theme]) != _bare(said_b[theme])
    ]


def best(pairs: Iterable[Pair], score: dict[tuple[Any, Any], float]) -> list[Pair]:
    """The nearest pair of each situation. A passage is used once."""
    order = {theme.name: place for place, theme in enumerate(THEMES)}
    chosen: list[Pair] = []
    used: set[Any] = set()
    for pair in sorted(
        pairs,
        key=lambda p: (
            -score.get((p.a["id"], p.b["id"]), 0),
            order[p.theme],
            p.a["seq"],
            p.b["seq"],
        ),
    ):
        keys = {pair.theme, pair.a["id"], pair.b["id"]}
        if not keys & used:
            used |= keys
            chosen.append(pair)
    return chosen[:PAIRS]


def confirmed(pairs: list[Pair], raw: str) -> list[tuple[Pair, str]]:
    """The final gate. A pair stays only when the model found the situation in both passages, each
    one alone. A missing, double or unclear answer counts as "not shown"."""
    given: dict[int, set[int]] = {}
    for line in raw.splitlines():
        reply = re.fullmatch(r"\s*(\d{1,2})\s*\|.*\|\s*([012])\s*\.?\s*", line)
        if reply:
            given.setdefault(int(reply[1]), set()).add(int(reply[2]))
    answers = {number: only for number, (only, *more) in given.items() if not more}
    links = []
    for place, pair in enumerate(pairs):
        side_a, side_b = answers.get(2 * place + 1, 0), answers.get(2 * place + 2, 0)
        if (
            side_a
            and side_b
            and pair.quote_a in pair.a["content"]
            and pair.quote_b in pair.b["content"]
        ):
            theme = BY_NAME[pair.theme]
            links.append((pair, in_words(theme, pair.a["title"], side_a, pair.b["title"], side_b)))
    return links


def _questions(pairs: list[Pair]) -> str:
    """Each passage alone, without its book. Nothing says that two of them belong together."""
    parts = []
    for place, pair in enumerate(pairs):
        one, two = BY_NAME[pair.theme].sides
        for side, (row, quote) in enumerate(((pair.a, pair.quote_a), (pair.b, pair.quote_b)), 1):
            parts.append(
                f'<passage number="{2 * place + side}">\n{_quiet(row["content"][:EACH_PASSAGE])}\n'
                f"</passage>\nMarked sentence: {_quiet(quote)}\n1 = {one}\n2 = {two}\n0 = neither"
            )
    return "\n\n".join(parts)


def _quiet(text: str) -> str:
    return re.sub(r"<(?=/?passage\b)", "(", inert(text), flags=re.IGNORECASE)


def _bare(text: str) -> str:
    return re.sub(r"\W+", "", text).lower()


async def _memory(
    conn: Connection, reader_id: UUID, pair: Pair, language: str
) -> dict[str, Any] | None:
    """What the reader said about one of the two passages. Never a thought from another scene."""
    found = await (
        await conn.execute(
            "select m.id, m.kind, m.text from memories m where m.reader_id = %(reader)s"
            " and m.status = 'active' and m.text <> all(%(language)s) and exists (select 1"
            "  from reader_events e where e.event_id = any(m.event_ids)"
            "  and e.reader_id = m.reader_id and e.passage_id in (%(a)s, %(b)s))"
            " order by m.updated_at desc limit 5",
            {
                "reader": reader_id,
                "language": list(LANGUAGE_MEMORY.values()),
                "a": pair.a["id"],
                "b": pair.b["id"],
            },
        )
    ).fetchall()
    notes = [row for row in found if not is_wish(row["kind"], row["text"], False)]
    return next(iter(await with_own_words(conn, reader_id, notes, language)), None)
