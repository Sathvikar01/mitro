"""History shows recorded rows only. There are no estimates and no invented activity."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from mitro.ai.validation import saved_answer
from mitro.db import Connection
from mitro.errors import not_found
from mitro.memory import insights, own_words, writer
from mitro.paging import PAGE, after, mark
from mitro.reading.highlights import highlights_of

# "note" is what the reader wrote: the reflections, and the highlights with a note.
EntryType = Literal["session", "question", "reflection", "wish", "highlight", "note"]

_ENTRIES = """
select * from (
  select 'session' as type, id, started_at as at from reading_sessions
    where reader_id = %(reader)s
  union all
  select case event_type when 'QUESTION_ASKED' then 'question'
      when 'REFLECTION_RECORDED' then 'reflection' else 'wish' end, event_id, created_at
    from reader_events where reader_id = %(reader)s
      and (event_type in ('QUESTION_ASKED', 'REFLECTION_RECORDED')
        or event_type = 'PREFERENCE_STATED' and payload ->> 'preference' = 'in_own_words')
  union all
  select 'highlight', id, created_at from highlights where reader_id = %(reader)s
    and (%(type)s::text is distinct from 'note' or note is not null)
) entries
where (%(type)s::text is null or type = %(type)s
    or %(type)s = 'note' and type in ('reflection', 'highlight'))
  and (%(at)s::timestamptz is null or (at, id) < (%(at)s, %(id)s::uuid))
order by at desc, id desc limit %(limit)s + 1
"""


async def get_history(
    conn: Connection,
    reader_id: UUID,
    only: EntryType | None = None,
    before: str | None = None,
    limit: int = PAGE,
) -> dict[str, Any]:
    """One page of the entries, newest first. `next` is the start of the page after it."""
    at, last = after(before)
    found = await (
        await conn.execute(
            _ENTRIES,
            {"reader": reader_id, "type": only, "at": at, "id": last, "limit": limit},
        )
    ).fetchall()
    page = found[:limit]
    ids: dict[str, list[UUID]] = {}
    for entry in page:
        ids.setdefault(entry["type"], []).append(entry["id"])

    async def rows(query: str, *types: str) -> list[dict[str, Any]]:
        wanted = [id_ for type_ in types for id_ in ids.get(type_, [])]
        if not wanted:
            return []
        return await (await conn.execute(query, {"reader": reader_id, "ids": wanted})).fetchall()

    sessions = await rows(
        """
        select s.id, s.book_id, b.title as book_title, s.started_at, s.last_activity_at,
          s.ended_at, s.end_reason, s.start_seq, s.end_seq, s.without_memory,
          cs.title as start_chapter, ce.title as end_chapter,
          count(e.*) filter (where e.event_type = 'QUESTION_ASKED') as questions,
          count(e.*) filter (where e.event_type = 'PASSAGE_HIGHLIGHTED') as highlights
        from reading_sessions s
        join books b on b.id = s.book_id
        left join chapters cs on cs.book_id = s.book_id
          and s.start_seq between cs.first_seq and cs.last_seq
        left join chapters ce on ce.book_id = s.book_id
          and s.end_seq between ce.first_seq and ce.last_seq
        left join reader_events e on e.session_id = s.id
        where s.reader_id = %(reader)s and s.id = any(%(ids)s)
        group by s.id, b.title, cs.title, ce.title
        order by s.started_at desc, s.id desc
        """,
        "session",
    )
    statements = await rows(
        """
        select e.event_id, e.created_at, e.event_type, e.book_id, b.title as book_title, e.payload
        from reader_events e left join books b on b.id = e.book_id
        where e.reader_id = %(reader)s and e.event_id = any(%(ids)s)
        order by e.created_at desc, e.event_id desc
        """,
        "reflection",
        "wish",
    )
    return {
        "sessions": sessions,
        "questions": await _questions(conn, reader_id, ids.get("question", [])),
        "reflections": [r for r in statements if r["event_type"] == "REFLECTION_RECORDED"],
        "preferences": [r for r in statements if r["event_type"] == "PREFERENCE_STATED"],
        "highlights": await highlights_of(conn, reader_id, ids.get("highlight", [])),
        "next": mark(page[-1]["at"], page[-1]["id"]) if len(found) > limit else None,
    }


async def questions_of_chapter(
    conn: Connection, reader_id: UUID, book_id: UUID, chapter: int
) -> list[dict[str, Any]]:
    """The answered questions that stand beside a chapter: beside the passage of the first quote."""
    rows = await (
        await conn.execute(
            "select x.payload ->> 'question_event_id' as id from reader_events x"
            " join passages p on p.id::text = x.payload #>> '{citations,0,passage_id}'"
            " join chapters c on c.id = p.chapter_id"
            " where x.reader_id = %s and x.book_id = %s and x.event_type = 'EXPLANATION_GENERATED'"
            " and c.book_id = %s and c.ordinal = %s",
            (reader_id, book_id, book_id, chapter),
        )
    ).fetchall()
    return await _questions(conn, reader_id, [UUID(row["id"]) for row in rows])


async def _questions(conn: Connection, reader_id: UUID, ids: list[UUID]) -> list[dict[str, Any]]:
    if not ids:
        return []
    questions = await (
        await conn.execute(
            """
            select q.event_id, q.created_at, q.book_id, b.title as book_title,
              q.payload as question,
              x.event_id as explanation_event_id, x.payload as explanation,
              (select coalesce(jsonb_agg(jsonb_build_object('memory_id', m.id, 'kind', m.kind,
                  'text', m.text, 'note', n.note) order by n.note is null, m.id), '[]'::jsonb)
                from memory_notes n join memories m on m.id = n.memory_id
                where n.explanation_event_id = x.event_id and m.status = 'active') as memories
            from reader_events q
            left join books b on b.id = q.book_id
            left join reader_events x on x.reader_id = q.reader_id
              and x.idempotency_key = 'explanation:' || q.event_id
            where q.reader_id = %(reader)s and q.event_id = any(%(ids)s)
            order by q.created_at desc, q.event_id desc
            """,
            {"reader": reader_id, "ids": ids},
        )
    ).fetchall()
    own = await own_words.shown(
        conn,
        reader_id,
        {q["explanation_event_id"]: q["explanation"] for q in questions if q["explanation"]},
    )
    for q in questions:
        if q["explanation"]:
            q["explanation"]["answer"] = saved_answer(q["explanation"])
        q["memories"] += own.get(q["explanation_event_id"], [])
    answered = {q["explanation_event_id"]: q["memories"] for q in questions if q["explanation"]}
    await insights.attach(conn, reader_id, answered)
    return questions


async def delete_event(conn: Connection, reader_id: UUID, event_id: UUID) -> None:
    """Delete one event and the events that repeat its words (question, transcript, answer)."""
    await writer.lock(conn, reader_id)
    row = await (
        await conn.execute(
            "select event_id, payload ->> 'transcript_event_id' as transcript from reader_events"
            " where event_id = %s and reader_id = %s",
            (event_id, reader_id),
        )
    ).fetchone()
    if row is None:
        raise not_found("This entry")
    linked = [str(event_id), *([row["transcript"]] if row["transcript"] else [])]
    await conn.execute(
        "delete from reader_events where reader_id = %s and (event_id = any(%s::uuid[])"
        " or payload ->> 'question_event_id' = any(%s)"
        " or payload ->> 'transcript_event_id' = any(%s))",
        (reader_id, linked, linked, linked),
    )


async def delete_history(conn: Connection, reader_id: UUID, book_id: UUID | None) -> None:
    """Delete events, highlights, sessions, progress and what the companion made from them,
    for one book or for all books."""
    await writer.lock(conn, reader_id)
    await conn.execute(
        "delete from connections c where reader_id = %s and (%s::uuid is null or exists"
        " (select 1 from passages p where p.id in (c.passage_a, c.passage_b) and p.book_id = %s))",
        (reader_id, book_id, book_id),
    )
    await conn.execute("delete from connection_checks where reader_id = %s", (reader_id,))
    await conn.execute(
        "update telegram_links set book_id = null, chosen_at = null"
        " where reader_id = %s and (%s::uuid is null or book_id = %s)",
        (reader_id, book_id, book_id),
    )
    # The id of a book or of a highlight. The day stays, so that it gets no second message.
    await conn.execute(
        "update deliveries d set about = null where reader_id = %s and about is not null"
        " and (%s::uuid is null or starts_with(about, %s::text) or exists (select 1"
        "  from highlights h where h.id::text = d.about and h.book_id = %s))",
        (reader_id, book_id, book_id, book_id),
    )
    for table in (
        "reader_events",
        "highlights",
        "reading_sessions",
        "reading_progress",
        "briefings",
        "briefing_scenes",
        "chapter_recaps",
        "briefing_hides",
        "reading_plans",
        "memory_reviews",
        "memory_moments",
    ):
        await conn.execute(
            f"delete from {table} where reader_id = %s and (%s::uuid is null or book_id = %s)",
            (reader_id, book_id, book_id),
        )


async def get_usage(conn: Connection, reader_id: UUID) -> list[dict[str, Any]]:
    return await (
        await conn.execute(
            "select service, model, count(*) as calls,"
            " count(*) filter (where status <> 'ok') as failed,"
            " count(*) filter (where attempt > 1) as retries,"
            " percentile_cont(0.5) within group (order by latency_ms)::int as median_ms,"
            " percentile_cont(0.95) within group (order by latency_ms)::int as p95_ms,"
            " coalesce(sum(input_tokens), 0)::int as input_tokens,"
            " coalesce(sum(output_tokens), 0)::int as output_tokens,"
            " sum(cost_inr)::float as cost_inr"
            " from model_calls where reader_id = %s group by service, model order by service",
            (reader_id,),
        )
    ).fetchall()
