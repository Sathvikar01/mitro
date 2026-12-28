"""Links between two pages of the Journal.

The reader makes them and says how the two belong together. Mitro can show pages of other books that
are close in meaning. That is only a hint: nothing is linked until the reader does it, and a pair
that the reader hides does not come back. The answers do not read the links, so the words of one
book do not come into an answer about another one.
"""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from mitro.db import Connection
from mitro.errors import ApiError, not_found
from mitro.memory.recall import list_memories
from mitro.memory.writer import lock

Relation = Literal["same", "different", "own"]
MAX_LINKS = 200
MAX_NEAR = 3
# No development set measured this limit. It only decides which pages the reader sees as a hint.
NEAR = 0.72

# All the evidence of page `m` is on pages that the reader has reached in that book.
EVIDENCE_IS_OPEN = """not exists (
    select 1 from reader_events e join passages p on p.id = e.passage_id
    left join reading_progress r on r.reader_id = {m}.reader_id and r.book_id = p.book_id
    where e.event_id = any({m}.event_ids) and r.completed_at is null
      and p.seq > coalesce(r.furthest_seq, 0))"""
_OPEN = "{m}.status = 'active' and {m}.kind <> 'preference' and " + EVIDENCE_IS_OPEN


async def all_links(conn: Connection, reader_id: UUID) -> list[dict[str, Any]]:
    """The links with both pages, newest first. A link without one of its pages is left out."""
    rows = await (
        await conn.execute(
            "select l.id, l.relation, l.name, l.created_at, l.one, l.two from memory_links l"
            " join memories a on a.id = l.one join memories b on b.id = l.two"
            f" where l.reader_id = %s and {_OPEN.format(m='a')} and {_OPEN.format(m='b')}"
            " order by l.created_at desc, l.id limit %s",
            (reader_id, MAX_LINKS),
        )
    ).fetchall()
    pages = await _pages(conn, reader_id, [end for row in rows for end in (row["one"], row["two"])])
    return [{**row, "one": pages[row["one"]], "two": pages[row["two"]]} for row in rows]


async def near(conn: Connection, reader_id: UUID, memory_id: UUID) -> list[dict[str, Any]]:
    """Pages of other books that are close in meaning, for the reader to look at."""
    rows = await (
        await conn.execute(
            "select b.id from memories a join memories b on b.reader_id = a.reader_id"
            "  and b.book_id <> a.book_id"
            " cross join lateral (select 1 - (a.embedding operator(extensions.<=>) b.embedding)"
            "   as similarity) s"
            " where a.id = %(id)s and a.reader_id = %(reader)s and s.similarity >= %(near)s"
            f"  and {_OPEN.format(m='a')} and {_OPEN.format(m='b')}"
            "  and not exists (select 1 from memory_links l"
            "    where l.one = least(a.id, b.id) and l.two = greatest(a.id, b.id))"
            "  and not exists (select 1 from memory_link_hides h"
            "    where h.one = least(a.id, b.id) and h.two = greatest(a.id, b.id))"
            " order by s.similarity desc, b.id limit %(most)s",
            {"id": memory_id, "reader": reader_id, "near": NEAR, "most": MAX_NEAR},
        )
    ).fetchall()
    pages = await _pages(conn, reader_id, [row["id"] for row in rows])
    return [pages[row["id"]] for row in rows]


async def connect(
    conn: Connection, reader_id: UUID, one: UUID, two: UUID, relation: Relation, name: str | None
) -> UUID:
    """Link two pages. The same pair again only changes how they belong together."""
    if relation != "own":
        name = None
    elif not name:
        raise ApiError(422, "no_name", "Write how the two pages belong together.")
    pair = await _pair(conn, reader_id, one, two)
    await conn.execute("delete from memory_link_hides where one = %s and two = %s", pair)
    older = await (
        await conn.execute(
            "delete from memory_links where one = %s and two = %s returning id, created_at", pair
        )
    ).fetchone()
    row = await (
        await conn.execute(
            "insert into memory_links (id, reader_id, one, two, relation, name, created_at) values"
            " (coalesce(%s, gen_random_uuid()), %s, %s, %s, %s, %s, coalesce(%s, now()))"
            " returning id",
            (
                older and older["id"],
                reader_id,
                *pair,
                relation,
                name,
                older and older["created_at"],
            ),
        )
    ).fetchone()
    assert row is not None
    return row["id"]


async def hide(conn: Connection, reader_id: UUID, one: UUID, two: UUID) -> None:
    """Do not show this pair as a hint again. A link that the reader made stays."""
    pair = await _pair(conn, reader_id, one, two)
    await conn.execute(
        "insert into memory_link_hides (one, two, reader_id) values (%s, %s, %s)"
        " on conflict do nothing",
        (*pair, reader_id),
    )


async def disconnect(conn: Connection, reader_id: UUID, link_id: UUID) -> None:
    """Both pages stay, and Mitro does not show the pair as a hint again."""
    await lock(conn, reader_id)
    row = await (
        await conn.execute(
            "delete from memory_links where id = %s and reader_id = %s returning one, two",
            (link_id, reader_id),
        )
    ).fetchone()
    if row is None:
        raise not_found("This link")
    await conn.execute(
        "insert into memory_link_hides (one, two, reader_id) values (%s, %s, %s)"
        " on conflict do nothing",
        (row["one"], row["two"], reader_id),
    )


async def _pair(conn: Connection, reader_id: UUID, one: UUID, two: UUID) -> tuple[UUID, UUID]:
    """The two pages in the order of the table, when both can be linked."""
    await lock(conn, reader_id)
    if one == two:
        raise ApiError(422, "same_page", "Choose two different pages.")
    rows = await (
        await conn.execute(
            f"select m.id, m.kind, {_OPEN.format(m='m')} as open from memories m"
            " where m.reader_id = %s and m.id in (%s, %s) order by m.id",
            (reader_id, one, two),
        )
    ).fetchall()
    if len(rows) != 2:
        raise not_found("This page")
    if any(row["kind"] == "preference" for row in rows):
        raise ApiError(422, "not_a_page", "A wish about the answers cannot be linked.")
    if not all(row["open"] for row in rows):
        raise ApiError(409, "memory_changed", "This page changed a moment ago. Look at it again.")
    return rows[0]["id"], rows[1]["id"]


async def _pages(conn: Connection, reader_id: UUID, ids: list[UUID]) -> dict[UUID, dict[str, Any]]:
    if not ids:
        return {}
    found = await list_memories(conn, reader_id, memory_ids=ids, limit=len(ids))
    return {page["id"]: page for page in found}
