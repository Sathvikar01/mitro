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
import zlib
from collections.abc import Iterable
from itertools import combinations
from typing import Any, Literal, NamedTuple
from uuid import UUID

from mitro.ai.limits import enforce_limits
from mitro.ai.prompts import THEME_CHECK_PROMPT, load
from mitro.ai.sarvam import HOLD_CONNECTION, CallLog, SarvamClient, SarvamError
from mitro.companion.themes import (
    ANY_LETTERS,
    BY_NAME,
    THEMES,
    in_words,
    opening,
    sentences_with,
    weight,
)
from mitro.db import Connection, Database
from mitro.errors import not_found
from mitro.memory.fresh import resting
from mitro.memory.own_words import with_own_words
from mitro.memory.pick import inert
from mitro.memory.recall import LANGUAGE_MEMORY, is_wish

MIN_READ = 12  # Passages read in a book before it can take part.
MOST_ASKED = 12  # Passages that one look asks about.
MOST_LINKS = 2  # Links that one look may add. A few good ones are worth more than many.
EACH_PASSAGE = 900  # Characters of one passage.


class Side(NamedTuple):
    theme: str
    row: dict[str, Any]  # The passage: id, book_id, title, seq, content.
    quote: str

    @property
    def key(self) -> str:
        """One question. Another sentence or another prompt is a new question."""
        asked = zlib.crc32(f"{THEME_CHECK_PROMPT} {self.quote}".encode())
        return f"{self.theme}:{self.row['id']}:{asked:x}"


Pair = tuple[Side, Side]
Answers = dict[str, int]  # What each passage showed: 0, 1 or 2. Asked once for each situation.

# Every read passage that may hold a cue.
_FOUND = """
select p.id, p.book_id, p.seq, p.content, b.title
from reading_progress r join passages p on p.book_id = r.book_id and p.seq <= r.furthest_seq
join books b on b.id = p.book_id
where r.reader_id = %(reader)s and r.furthest_seq >= %(least)s
  and p.kind = 'text' and lower(p.content) ~ %(letters)s
  and not exists (select 1 from connections c where c.reader_id = %(reader)s
    and p.id in (c.passage_a, c.passage_b))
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
    """Look for new links. Paid at most once in 20 hours, and never again for an answer."""
    async with db.reader_tx(reader_id) as conn:
        found = await (
            await conn.execute(
                "select count(*) as books, string_agg(book_id || ':' || furthest_seq, ','"
                " order by book_id) as state from reading_progress"
                " where reader_id = %s and furthest_seq >= %s",
                (reader_id, MIN_READ),
            )
        ).fetchone()
        assert found is not None
        if found["books"] < 2:
            return "idle"
        # The row is the claim: a second request at the same time changes nothing and stops.
        claim = await (
            await conn.execute(
                "insert into connection_checks as c (reader_id, state) values (%s, %s)"
                " on conflict (reader_id) do update set state = excluded.state, checked_at = now()"
                " where c.state <> excluded.state and c.checked_at < now() - interval '20 hours'"
                " returning answers",
                (reader_id, found["state"]),
            )
        ).fetchone()
        if claim is None:
            return "idle"
        answers: Answers = claim["answers"]
        pairs = await _candidates(conn, reader_id, answers)
        if not pairs:
            return "none"
        asked = list({s.key: s for pair in pairs for s in pair if s.key not in answers}.values())
        profile = await (
            await conn.execute("select answer_language from profiles where id = %s", (reader_id,))
        ).fetchone()
        assert profile is not None
        language = profile["answer_language"]
        log = CallLog()
        if asked:
            await enforce_limits(conn, reader_id, sarvam, log, HOLD_CONNECTION)

    if asked:
        try:
            raw = await sarvam.chat(
                [
                    {"role": "system", "content": load(THEME_CHECK_PROMPT)},
                    {"role": "user", "content": questions(asked)},
                ],
                log,
                prompt_version=THEME_CHECK_PROMPT,
                max_tokens=500,
            )
        except SarvamError:
            async with db.reader_tx(reader_id) as conn:  # Not looked at: the next visit may try.
                await conn.execute(
                    "update connection_checks set state = '', checked_at = now() - interval '1 day'"
                    " where reader_id = %s",
                    (reader_id,),
                )
            return "none"
        finally:
            async with db.reader_tx(reader_id) as conn:
                await log.save(conn, reader_id)
        answers = answers | read_answers(asked, raw)

    added = 0
    async with db.reader_tx(reader_id) as conn:
        await conn.execute(
            "update connection_checks set answers = %s where reader_id = %s",
            (json.dumps(answers), reader_id),
        )
        for (a, b), idea in confirmed(pairs, answers)[:MOST_LINKS]:
            note = await _memory(conn, reader_id, (a, b), language)
            link = {
                "passage_a": a.row["id"],
                "passage_b": b.row["id"],
                "quote_a": a.quote,
                "quote_b": b.quote,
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
        if await _candidates(conn, reader_id, answers):
            # More to ask or to show. The next look needs no new page, only the 20 hours.
            await conn.execute(
                "update connection_checks set state = '' where reader_id = %s", (reader_id,)
            )
    return "found" if added else "none"


async def _candidates(conn: Connection, reader_id: UUID, answers: Answers) -> list[Pair]:
    rows = await (
        await conn.execute(_FOUND, {"reader": reader_id, "least": MIN_READ, "letters": ANY_LETTERS})
    ).fetchall()
    used = await (
        await conn.execute(
            "select a.book_id as one, b.book_id as two, k.idea from connections k"
            " join passages a on a.id = k.passage_a join passages b on b.id = k.passage_b"
            " where k.reader_id = %s and k.prompt_version = %s",
            (reader_id, THEME_CHECK_PROMPT),
        )
    ).fetchall()
    # One link for a situation and two books, also when the reader removed it.
    done = {
        (theme.name, frozenset((row["one"], row["two"])))
        for row in used
        for theme in THEMES
        if row["idea"].startswith(opening(theme))
    }
    return choose(rows, answers, done)


def choose(
    rows: list[dict[str, Any]],
    answers: Answers,
    done: Iterable[tuple[str, frozenset[Any]]] = (),
) -> list[Pair]:
    """For each situation, one pair from two books: a passage that showed it before, or else the
    strongest sentence that was not asked about. A passage is used once."""
    said: dict[str, dict[Any, tuple[tuple[Any, ...], Side]]] = {theme.name: {} for theme in THEMES}
    for row in rows:
        for theme, quote in sentences_with(row["content"]).items():
            side = Side(theme, row, quote)
            answer = answers.get(side.key)
            if answer == 0:
                continue
            strength = (bool(answer), weight(quote), row["seq"])  # The latest page wins a tie.
            best = said[theme].get(row["book_id"])
            if best is None or strength > best[0]:
                said[theme][row["book_id"]] = (strength, side)
    skip = set(done)
    options = [
        ((bool(p[0]) + bool(q[0]), p[1] + q[1]), a, b)
        for theme, books in said.items()
        for (p, a), (q, b) in combinations(books.values(), 2)
        if (theme, frozenset((a.row["book_id"], b.row["book_id"]))) not in skip
        and a.row["title"] != b.row["title"]
        and _bare(a.quote) != _bare(b.quote)
    ]
    chosen: list[Pair] = []
    taken: set[Any] = set()
    asked = 0
    for _, a, b in sorted(options, key=lambda option: option[0], reverse=True):
        keys = {a.theme, a.row["id"], b.row["id"]}
        new = sum(side.key not in answers for side in (a, b))
        if not keys & taken and asked + new <= MOST_ASKED:
            asked += new
            taken |= keys
            chosen.append((a, b))
    return chosen


def read_answers(asked: list[Side], raw: str) -> Answers:
    """One clear answer for each passage. A double or unclear one is "not shown". A missing one, as
    after a reply that was cut, stays open: it gives no link now, and a later look may ask again."""
    lines: dict[int, list[str]] = {}
    for line in raw.splitlines():
        if number := re.match(r"\W*(\d{1,2})\b", line):
            lines.setdefault(int(number[1]), []).append(line)
    answers = {}
    for number, side in enumerate(asked, start=1):
        given = lines.get(number)
        if not given:
            continue
        reply = (
            re.fullmatch(r"\s*\d{1,2}\s*\|\s*[^|\s][^|]*\|\s*([012])\.?\s*", given[0])
            if len(given) == 1
            else None
        )
        answers[side.key] = int(reply[1]) if reply else 0
    return answers


def confirmed(pairs: list[Pair], answers: Answers) -> list[tuple[Pair, str]]:
    """The final gate: both passages show the situation, each one alone, and hold their quote.
    Two books that differ come first, because they say more than two that agree."""
    links = []
    for a, b in pairs:
        side_a, side_b = answers.get(a.key, 0), answers.get(b.key, 0)
        if side_a and side_b and all(side.quote in side.row["content"] for side in (a, b)):
            says = in_words(BY_NAME[a.theme], a.row["title"], side_a, b.row["title"], side_b)
            links.append((side_a == side_b, (a, b), says))
    links.sort(key=lambda link: link[0])
    return [(pair, says) for _, pair, says in links]


def questions(asked: list[Side]) -> str:
    """Each passage alone, without its book. Nothing says that two of them belong together."""
    parts = []
    for number, (theme, row, quote) in enumerate(asked, start=1):
        one, two = BY_NAME[theme].sides
        parts.append(
            f'<passage number="{number}">\n{_quiet(_around(row["content"], quote))}\n'
            f"</passage>\nMarked sentence: {_quiet(quote)}\n1 = {one}\n2 = {two}\n0 = neither"
        )
    return "\n\n".join(parts)


def _around(text: str, quote: str) -> str:
    """The part of a long passage with the quote in its middle."""
    start = max(
        0, min(text.find(quote) + (len(quote) - EACH_PASSAGE) // 2, len(text) - EACH_PASSAGE)
    )
    return text[start : start + EACH_PASSAGE]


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
            # A memory from more than one place could show words about the other place.
            " and not exists (select 1 from reader_events e where e.event_id = any(m.event_ids)"
            "  and e.reader_id = m.reader_id and e.author = 'reader'"
            "  and (e.passage_id is null or e.passage_id not in (%(a)s, %(b)s)))"
            " order by m.updated_at desc limit 5",
            {
                "reader": reader_id,
                "language": list(LANGUAGE_MEMORY.values()),
                "a": pair[0].row["id"],
                "b": pair[1].row["id"],
            },
        )
    ).fetchall()
    rest = await resting(conn, reader_id, [row["id"] for row in found])
    notes = [
        row
        for row in found
        if row["id"] not in rest and not is_wish(row["kind"], row["text"], False)
    ]
    return next(iter(await with_own_words(conn, reader_id, notes, language)), None)
