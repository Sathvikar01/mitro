"""Links between two books that the reader has read in.

The database finds near passages. The model chooses at most one pair and says what they share.
The quotes come from the books, the note comes from the reader, and the idea stays a suggestion.
"""

from __future__ import annotations

import re
from typing import Any, Literal
from uuid import UUID

from serene_reads.ai import retrieval
from serene_reads.ai.answers import _inert, enforce_limits
from serene_reads.ai.prompts import CONNECT_PROMPT, connect_system_prompt
from serene_reads.ai.sarvam import CallLog, SarvamClient, SarvamError
from serene_reads.ai.validation import (
    InvalidAnswer,
    PersonalNote,
    check_prose,
    latin_names,
    locate_quote,
    personal_notes,
)
from serene_reads.companion.briefing import sections_of
from serene_reads.db import Connection, Database
from serene_reads.errors import not_found
from serene_reads.memory.recall import LANGUAGE_MEMORY, is_wish

MIN_READ = 12  # Passages read in a book before it can take part.
PAIRS = 6
EACH_PAIR = 900  # Characters of one passage.

# The nearest pairs, at most one for each passage, without pairs that the reader has seen.
_PAIRS = """
with mine as (
  select r.book_id, r.furthest_seq, row_number() over (order by r.updated_at desc) as place
  from reading_progress r where r.reader_id = %(reader)s and r.furthest_seq >= %(least)s
), near as (
  select a.id as a, b.id as b, 1 - (a.embedding operator(extensions.<=>) b.embedding) as score
  from mine one join mine two on two.place > one.place
  join passages a on a.book_id = one.book_id and a.seq <= one.furthest_seq
    and a.seq > one.furthest_seq - 400 and a.kind = 'text' and char_length(a.content) >= 140
  cross join lateral (
    select b.id, b.embedding from passages b
    where b.book_id = two.book_id and b.seq <= two.furthest_seq and b.kind = 'text'
      and char_length(b.content) >= 140 and b.embedding is not null
    order by b.embedding operator(extensions.<=>) a.embedding limit 1
  ) as b
  where one.place = 1 and a.embedding is not null
), fresh as (
  select near.*, row_number() over (partition by near.b order by near.score desc) as rank
  from near where not exists (select 1 from connections c where c.reader_id = %(reader)s
    and (c.passage_a in (near.a, near.b) or c.passage_b in (near.a, near.b)))
)
select a, b from fresh where rank = 1 order by score desc limit %(pairs)s
"""

_LIST = """
select k.id, k.idea, k.note, k.memory_id, k.language, k.created_at,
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
    return await (await conn.execute(_LIST, (reader_id, most))).fetchall()


async def dismiss(conn: Connection, reader_id: UUID, connection_id: UUID) -> None:
    """The row stays, so that the same passages are never offered again."""
    done = await conn.execute(
        "update connections set status = 'dismissed' where id = %s and reader_id = %s",
        (connection_id, reader_id),
    )
    if done.rowcount == 0:
        raise not_found("This connection")


async def refresh(db: Database, sarvam: SarvamClient, reader_id: UUID) -> Outcome:
    """Look for one new link. Paid at most once in 20 hours, and only after more reading."""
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
        claim = await conn.execute(
            "insert into connection_checks as c (reader_id, state) values (%s, %s)"
            " on conflict (reader_id) do update set state = excluded.state, checked_at = now()"
            " where c.state <> excluded.state and c.checked_at < now() - interval '20 hours'"
            " returning 1",
            (reader_id, found["state"]),
        )
        if await claim.fetchone() is None:
            return "idle"
        await enforce_limits(conn, reader_id, sarvam)
        rows = await (
            await conn.execute(_PAIRS, {"reader": reader_id, "least": MIN_READ, "pairs": PAIRS})
        ).fetchall()
        if not rows:
            return "none"
        pairs = await _load(conn, reader_id, rows)
        notes = await _memories(conn, reader_id, rows)
        profile = await (
            await conn.execute("select answer_language from profiles where id = %s", (reader_id,))
        ).fetchone()
        assert profile is not None
    language = profile["answer_language"]

    log = CallLog()
    messages = [
        {"role": "system", "content": connect_system_prompt(language)},
        {"role": "user", "content": _user_message(pairs, notes)},
    ]
    try:
        raw = await sarvam.chat(messages, log, prompt_version=CONNECT_PROMPT, max_tokens=600)
        async with db.reader_tx(reader_id) as conn:
            link = await _check(conn, raw, pairs, notes, language)
    except SarvamError:
        return "none"
    except InvalidAnswer:
        # There is no second try: no link is better than a weak one.
        log.rows[-1].update(status="invalid_output", error_code="invalid_connection")
        return "none"
    finally:
        async with db.reader_tx(reader_id) as conn:
            await log.save(conn, reader_id)
    if link is None:
        return "none"
    async with db.reader_tx(reader_id) as conn:
        # The database refuses a memory that was corrected or deleted while the model was writing.
        for some in (link, link | {"memory_id": None, "note": None}):
            saved = await conn.execute(
                f"insert into connections (reader_id, prompt_version, language, {', '.join(some)})"
                f" values (%s, %s, %s, {', '.join(['%s'] * len(some))}) on conflict do nothing",
                [reader_id, CONNECT_PROMPT, language, *some.values()],
            )
            if saved.rowcount:
                break
    return "found"


async def _load(
    conn: Connection, reader_id: UUID, rows: list[dict[str, Any]]
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    ids = [row[side] for row in rows for side in ("a", "b")]
    found = await (
        await conn.execute(
            "select p.id, p.book_id, p.content, b.title, r.furthest_seq from passages p"
            " join books b on b.id = p.book_id join reading_progress r on r.book_id = p.book_id"
            " and r.reader_id = %s and p.seq <= r.furthest_seq where p.id = any(%s)",
            (reader_id, ids),
        )
    ).fetchall()
    by_id = {row["id"]: row for row in found}
    return [(by_id[row["a"]], by_id[row["b"]]) for row in rows]


async def _memories(
    conn: Connection, reader_id: UUID, rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Up to three of the reader's thoughts that are nearest to one of the passages."""
    found = await (
        await conn.execute(
            "select m.id, m.kind, m.text from memories m where m.reader_id = %(reader)s"
            " and m.status = 'active' and m.embedding is not null and m.book_id is not null"
            " and m.text <> all(%(language)s)"
            " and not exists (select 1 from reader_events e join passages p on p.id = e.passage_id"
            "  left join reading_progress r on r.book_id = p.book_id and r.reader_id = m.reader_id"
            "  where e.event_id = any(m.event_ids) and p.seq > coalesce(r.furthest_seq, 0))"
            " order by (select min(p.embedding operator(extensions.<=>) m.embedding)"
            "  from passages p where p.id = any(%(ids)s)) limit 3",
            {
                "reader": reader_id,
                "language": list(LANGUAGE_MEMORY.values()),
                "ids": [row[side] for row in rows for side in ("a", "b")],
            },
        )
    ).fetchall()
    return [row for row in found if not is_wish(row["kind"], row["text"], False)]


def _user_message(
    pairs: list[tuple[dict[str, Any], dict[str, Any]]], notes: list[dict[str, Any]]
) -> str:
    parts = [
        f'<pair number="{n}">\nBook A, {_quiet(a["title"])}:\n{_quiet(a["content"][:EACH_PAIR])}'
        f"\n\nBook B, {_quiet(b['title'])}:\n{_quiet(b['content'][:EACH_PAIR])}\n</pair>"
        for n, (a, b) in enumerate(pairs, start=1)
    ]
    parts += [
        f'<memory ref="M{i}">\nThe reader: {_quiet(m["text"])}\n</memory>'
        for i, m in enumerate(notes, start=1)
    ]
    return "\n\n".join(parts)


def _quiet(text: str) -> str:
    return re.sub(r"<(?=/?pair\b)", "(", _inert(text), flags=re.IGNORECASE)


_HEADING = re.compile(r"^\s*(PAIR|QUOTE A|QUOTE B|IDEA|PERSONAL|NAMES):\s*(.*)$")


async def _check(
    conn: Connection,
    raw: str,
    pairs: list[tuple[dict[str, Any], dict[str, Any]]],
    notes: list[dict[str, Any]],
    language: str,
) -> dict[str, Any] | None:
    if re.match(r"\W*NONE\b", raw):
        return None
    sections = sections_of(raw, _HEADING)
    if not {"PAIR", "QUOTE A", "QUOTE B", "IDEA"} <= sections.keys():
        raise InvalidAnswer("The reply did not follow the required layout.")
    number = re.search(r"\d+", sections["PAIR"])
    if not number or not 1 <= int(number[0]) <= len(pairs):
        raise InvalidAnswer("PAIR is not one of the given numbers.")
    a, b = pairs[int(number[0]) - 1]
    quote_a = locate_quote(sections["QUOTE A"], a["content"], 16)
    quote_b = locate_quote(sections["QUOTE B"], b["content"], 16)
    if not quote_a or not quote_b:
        raise InvalidAnswer("A quote is not in its passage.")
    idea = check_prose(sections["IDEA"], language, 500)
    refs = frozenset(f"M{i}" for i in range(1, len(notes) + 1))
    kept: list[PersonalNote] = personal_notes(sections.get("PERSONAL", ""), refs, language)[:1]

    note = kept[0].text if kept else ""
    names = [n.strip(" .") for n in re.split(r"[,\n]", sections.get("NAMES", ""))]
    names = [n for n in names if 1 < len(n) < 60]
    if language == "en":
        names += latin_names(idea) + latin_names(note)
    openers = re.findall(r"(?:^|[.!?] )([A-Z][a-z]+)", f"{idea} {note}")
    # A name is fine only when the reader has met it in one of the two books.
    unread = [
        set(
            await retrieval.leaked_names(
                conn,
                side["book_id"],
                side["furthest_seq"],
                names,
                f"{a['title']} {a['content']} {b['title']} {b['content']}",
                openers,
            )
        )
        for side in (a, b)
    ]
    if unread[0] | unread[1]:
        raise InvalidAnswer("The reply used a name that the passages do not contain.")
    return {
        "passage_a": a["id"],
        "passage_b": b["id"],
        "quote_a": quote_a,
        "quote_b": quote_b,
        "idea": idea,
        "note": note or None,
        "memory_id": notes[int(kept[0].ref[1:]) - 1]["id"] if kept else None,
    }
