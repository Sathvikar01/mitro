"""What Mitro noticed between the memories: a thread (the same idea again) and a change of view.

`review.py` writes these links. Here they are only read. A link never changes a memory. It counts
while the reader has not dismissed it, all its memories are in use, and every statement behind them
is on a page that the reader has reached.

Answers read them too: an older view gives its place to the newer one (`newer`), and a note can show
what the reader thought before (`attach`). No call of a model is needed for that.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from mitro.db import Connection
from mitro.errors import not_found
from mitro.memory.reach import REACH, STATEMENTS

MAX_SHOWN = 20
KINDS = {"repeat": "thread", "conflict": "change"}  # A duplicate is never shown.

# The memories of each link in the order in which the reader said them. When the reader said the
# older view again after the review, the order is not the one of the reason any more. Then nobody
# knows what they think now, and the change does not count.
_LINKS = f"""
  select s.id, s.kind, s.reason, s.created_at, s.seen_at is not null as seen, x.memories, x.times
  from memory_suggestions s cross join lateral (
    select array_agg(o.id order by o.latest, o.id) as memories,
      array_agg(o.latest order by o.latest, o.id) as times,
      array_agg(o.id order by o.read, o.id) as as_read, bool_and(o.open) as open
    from (
      select m.id, r.read, w.latest,
        m.status = 'active' and m.kind <> 'preference' and w.open as open
      from (
        select q.memory_id, max(e.created_at) as read from memory_suggestion_sources q
        join reader_events e on e.event_id = q.event_id
        where q.suggestion_id = s.id group by q.memory_id
      ) r join memories m on m.id = r.memory_id
      cross join lateral (
        select max(e.created_at) as latest, bool_and(
          (p.id is null or g.completed_at is not null or p.seq <= coalesce(g.furthest_seq, 0))
          and (%(limit)s::int is null or (
            (p.book_id is distinct from %(here)s::uuid or p.seq <= %(limit)s)
            and (not %(only_here)s
              or coalesce({REACH.replace("%(book)s", "%(here)s::uuid")}, 0) <= %(limit)s)))
        ) as open
        from reader_events e left join passages p on p.id = e.passage_id
        left join reading_progress g on g.reader_id = e.reader_id and g.book_id = p.book_id
        where e.event_id = any({STATEMENTS})
      ) w
    ) o
  ) x
  where s.reader_id = %(reader)s and s.dismissed_at is null and s.kind = any(%(kinds)s)
    and (%(ids)s::uuid[] is null or s.id in (
      select i.suggestion_id from memory_suggestion_sources i where i.memory_id = any(%(ids)s)))
    and x.open and cardinality(x.memories) >= 2
    and (s.kind <> 'conflict' or (cardinality(x.memories) = 2 and x.memories = x.as_read))
  order by s.created_at desc, s.id"""


async def _links(
    conn: Connection,
    reader_id: UUID,
    *kinds: str,
    ids: Sequence[UUID] | None = None,
    here: UUID | None = None,
    limit: int | None = None,
    only_here: bool = False,
) -> list[dict[str, Any]]:
    """The links that count, newest first. `limit` is a place in the book `here`: a link with words
    about a later page does not count. With `only_here`, words that the reader said after they had
    read on do not count either."""
    return await (
        await conn.execute(
            _LINKS,
            {
                "reader": reader_id,
                "kinds": list(kinds),
                "ids": None if ids is None else list(ids),
                "here": here,
                "limit": limit,
                "only_here": only_here,
            },
        )
    ).fetchall()


async def pages(conn: Connection, reader_id: UUID, ids: Sequence[UUID]) -> dict[UUID, Any]:
    """Each memory with the newest words of the reader behind it, and where they said them."""
    if not ids:
        return {}
    rows = await (
        await conn.execute(
            "select distinct on (m.id) m.id as memory_id, m.text, w.words, e.created_at as said_at,"
            " coalesce(e.book_id, m.book_id) as book_id, b.title as book_title, p.seq,"
            " c.title as chapter_title"
            f" from memories m join reader_events e on e.event_id = any({STATEMENTS})"
            " cross join lateral (select coalesce(e.payload ->> 'question', e.payload ->> 'text',"
            "   e.payload ->> 'note', e.payload ->> 'value') as words) w"
            " left join books b on b.id = coalesce(e.book_id, m.book_id)"
            " left join passages p on p.id = e.passage_id"
            " left join chapters c on c.id = p.chapter_id"
            " where m.reader_id = %s and m.id = any(%s) and e.reader_id = m.reader_id"
            " and e.author = 'reader' and w.words is not null"
            " order by m.id, e.created_at desc, e.event_id",
            (reader_id, list(ids)),
        )
    ).fetchall()
    return {row["memory_id"]: row for row in rows}


async def all_insights(conn: Connection, reader_id: UUID) -> list[dict[str, Any]]:
    links = await _links(conn, reader_id, *KINDS)
    found = await pages(conn, reader_id, [i for link in links for i in link["memories"]])
    shown = []
    for link in links:
        sides = [found[i] for i in link["memories"] if i in found]
        if len(sides) != len(link["memories"]):  # Without the reader's words there is no proof.
            continue
        books = {page["book_id"] for page in sides if page["book_id"]}
        shown.append(
            {
                "id": link["id"],
                "kind": KINDS[link["kind"]],
                "reason": link["reason"],
                "across_books": len(books) > 1,
                "created_at": link["created_at"],
                "seen": link["seen"],
                "pages": sides,
            }
        )
    return shown[:MAX_SHOWN]


async def mark_seen(conn: Connection, reader_id: UUID, ids: list[UUID]) -> None:
    await conn.execute(
        "update memory_suggestions set seen_at = clock_timestamp()"
        " where reader_id = %s and id = any(%s) and seen_at is null",
        (reader_id, ids),
    )


async def dismiss(conn: Connection, reader_id: UUID, insight_id: UUID) -> None:
    """The row stays, so that a review does not link the same memories again."""
    result = await conn.execute(
        "update memory_suggestions set dismissed_at = coalesce(dismissed_at, clock_timestamp())"
        " where reader_id = %s and id = %s",
        (reader_id, insight_id),
    )
    if not result.rowcount:
        raise not_found("This link")


async def newer(
    conn: Connection,
    reader_id: UUID,
    here: UUID | None = None,
    limit: int | None = None,
    only_here: bool = False,
) -> dict[UUID, UUID]:
    """For each older view, the one that the reader has now. Of the same thought, the last one."""
    links = await _links(
        conn, reader_id, "conflict", "duplicate", here=here, limit=limit, only_here=only_here
    )
    after: dict[UUID, tuple[datetime, UUID]] = {}
    for link in links:
        last = (link["times"][-1], link["memories"][-1])
        for one in link["memories"][:-1]:
            after[one] = max(after.get(one, last), last)
    present = {}
    for one, (_, last) in after.items():
        while last in after:  # Each step goes to later words, so this ends.
            last = after[last][1]
        present[one] = last
    return present


async def attach(
    conn: Connection, reader_id: UUID, answers: dict[UUID, list[dict[str, Any]]]
) -> None:
    """Add `earlier` and `thread` to the notes next to the answers, by the id of each answer.

    They are not saved with the answer. So an old answer shows what Mitro noticed later, and it
    loses what the reader dismissed or deleted. When the question had the limit "only up to here",
    that limit counts here too.
    """
    for notes in answers.values():
        for note in notes:
            note.update(earlier=None, thread=None)
    named = {
        answer: [UUID(str(note["memory_id"])) for note in notes if note["memory_id"]]
        for answer, notes in answers.items()
    }
    named = {answer: ids for answer, ids in named.items() if ids}
    if not named:
        return
    groups: dict[tuple[UUID, int] | None, list[UUID]] = {}
    for answer, limit in (await _limits(conn, reader_id, list(named))).items():
        groups.setdefault(limit, []).append(answer)
    for limit, members in groups.items():
        links = await _links(
            conn,
            reader_id,
            *KINDS,
            ids=[i for answer in members for i in named[answer]],
            here=limit and limit[0],
            limit=limit and limit[1],
            only_here=limit is not None,
        )
        found = await pages(conn, reader_id, [i for link in links for i in link["memories"]])
        links = [link for link in links if all(i in found for i in link["memories"])]
        for note in (note for answer in members for note in answers[answer] if note["memory_id"]):
            _add(note, links, found)


def _add(note: dict[str, Any], links: list[dict[str, Any]], found: dict[UUID, Any]) -> None:
    """The newest links of this memory."""
    memory = UUID(str(note["memory_id"]))
    for link in links:
        if link["kind"] == "conflict":
            past, now = link["memories"]
            if now == memory and note["earlier"] is None:
                note["earlier"] = found[past]
        elif memory in link["memories"] and note["thread"] is None:
            others = [found[i] for i in link["memories"] if i != memory]
            note["thread"] = {"id": link["id"], "reason": link["reason"], "pages": others}


async def _limits(
    conn: Connection, reader_id: UUID, answers: list[UUID]
) -> dict[UUID, tuple[UUID, int] | None]:
    """The book and the place of each question that the reader limited, and None for the others.

    A question keeps the limit that it had. It was a choice of the reader when they had read further
    than that at the time.
    """
    rows = await (
        await conn.execute(
            "select x.event_id, q.book_id, (q.payload ->> 'furthest_seq')::int as place,"
            " (select (r.payload ->> 'furthest_seq')::int from reader_events r"
            "   where r.reader_id = q.reader_id and r.book_id = q.book_id"
            "   and r.event_type = 'READING_POSITION_UPDATED' and r.created_at <= q.created_at"
            "   order by r.created_at desc limit 1) as furthest"
            " from reader_events x join reader_events q on q.reader_id = x.reader_id"
            "   and q.event_id = (x.payload ->> 'question_event_id')::uuid"
            " where x.reader_id = %s and x.event_id = any(%s)",
            (reader_id, answers),
        )
    ).fetchall()
    return {
        row["event_id"]: (row["book_id"], row["place"])
        if row["place"] and row["place"] < (row["furthest"] or 0)
        else None
        for row in rows
    }
