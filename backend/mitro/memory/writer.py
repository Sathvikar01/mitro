"""The only code that changes memories. Each function needs a connection from `writer_tx`.

The words of a memory never change. A new version is a new row that supersedes the old one, so
the id is the revision: a change to an id that is no longer active is refused as stale.
"""

from __future__ import annotations

from collections.abc import Awaitable, Iterable, Sequence
from typing import Any
from uuid import UUID

from mitro import events
from mitro.db import Connection
from mitro.errors import ApiError, not_found
from mitro.memory.gate import STATEMENTS, Draft, Evidence, Kind, Rejected, check_safe

SCHEMA_VERSION = 1
# The table has the same limit. One run reads at most 24 statements.
MAX_EVIDENCE = 400
MAX_SUPPORT = 40  # Together with the evidence. More statements prove nothing more.
# The page shows the same limits before the reader pins a wish (web/lib/pins.ts).
_HIDES = ("memory_link_hides", ", created_at")
MAX_PINS = 3
MAX_PIN_CHARS = 600


async def lock(conn: Connection, reader_id: UUID) -> None:
    """One change at a time for each reader, until the transaction ends."""
    await conn.execute(
        "select pg_advisory_xact_lock(hashtextextended('memories:' || %s::text, 0))", (reader_id,)
    )


async def add(
    conn: Connection,
    reader_id: UUID,
    *,
    kind: Kind,
    text: str,
    event_ids: Iterable[UUID],
    book_id: UUID | None,
    vector: str | None,
    supersedes: UUID | None = None,
    typed: bool = False,
    closing: Sequence[Evidence] = (),
    quotes: Sequence[tuple[UUID, str]] | None = None,
) -> UUID:
    """`closing`: the words that make a run replace the older version. Empty: the reader does it.

    `quotes`: the exact words behind it. None: the new statements count as a whole."""
    events_of = list(dict.fromkeys(event_ids))
    # Never cut: a statement that is left out would not take the memory with it when it goes.
    if len(events_of) > MAX_EVIDENCE:
        raise Rejected("too_much_evidence")
    if supersedes:
        await _close(conn, reader_id, supersedes, "superseded", closing)
    row = await (
        await conn.execute(
            "insert into memories (reader_id, kind, text, event_ids, book_id, supersedes_id,"
            " schema_version, embedding, typed) values (%(reader)s, %(kind)s, %(text)s, %(events)s,"
            " %(book)s, %(older)s, %(schema)s, %(vector)s::extensions.vector,"
            # A wish that the reader typed is a wish in each later version too. A saved thought is
            # not: the next version has other words.
            " %(typed)s or exists (select 1 from reader_events e where e.reader_id = %(reader)s"
            "   and e.event_id = any(%(events)s) and e.event_type = 'PREFERENCE_STATED')"
            " or exists (select 1 from memories o where o.id = %(older)s"
            "   and o.reader_id = %(reader)s and o.typed and o.kind = 'preference')) returning id",
            {
                "reader": reader_id,
                "kind": kind,
                "text": text,
                "events": events_of,
                "book": book_id,
                "older": supersedes,
                "schema": SCHEMA_VERSION,
                "vector": vector,
                "typed": typed,
            },
        )
    ).fetchone()
    assert row is not None
    if supersedes:  # The older statements stay behind it, so their words do too.
        await conn.execute(
            "insert into memory_spans (memory_id, event_id, reader_id, start_at, end_at, quote)"
            " select n.id, s.event_id, s.reader_id, s.start_at, s.end_at, s.quote"
            " from memory_spans s join memories n on n.id = %s"
            " where s.memory_id = %s and s.event_id = any(n.event_ids)",
            (row["id"], supersedes),
        )
    if quotes is None:
        await conn.execute(
            "insert into memory_spans (memory_id, event_id, reader_id, start_at, end_at, quote)"
            " select n.id, e.event_id, e.reader_id, 0, char_length(w.said), w.said"
            " from memories n join reader_events e on e.event_id = any(n.event_ids)"
            " cross join lateral (select app.own_words(e.event_type, e.payload) as said) w"
            " where n.id = %s and w.said <> '' and not exists (select 1 from memories o"
            "   where o.id = n.supersedes_id and e.event_id = any(o.event_ids))"
            " on conflict do nothing",
            (row["id"],),
        )
    else:
        await quote(conn, reader_id, row["id"], quotes)
    return row["id"]


async def quote(
    conn: Connection, reader_id: UUID, memory_id: UUID, quotes: Sequence[tuple[UUID, str]]
) -> None:
    """Keep the place of the exact words behind a memory. The database compares them with the
    statement. A statement that is not behind the memory, above the limit, gets no row."""
    for event_id, words in quotes:
        await conn.execute(
            "insert into memory_spans (memory_id, event_id, reader_id, start_at, end_at, quote)"
            " select m.id, e.event_id, e.reader_id, p.place - 1,"
            "   p.place - 1 + char_length(%(words)s), %(words)s"
            " from memories m join reader_events e on e.reader_id = m.reader_id"
            " cross join lateral (select strpos(app.own_words(e.event_type, e.payload),"
            "   %(words)s) as place) p"
            " where m.id = %(memory)s and m.reader_id = %(reader)s and e.event_id = %(event)s"
            "  and (e.event_id = any(m.event_ids) or exists (select 1 from memory_support s"
            "    where s.memory_id = m.id and s.event_id = e.event_id))"
            " on conflict do nothing",
            {"memory": memory_id, "reader": reader_id, "event": event_id, "words": words},
        )


async def apply(
    conn: Connection, reader_id: UUID, draft: Draft, book_id: UUID | None, vector: str | None
) -> UUID:
    """Write one draft that passed the gate. Return the id of the memory that it made or closed."""
    if draft.action == "retract":
        assert draft.target is not None
        await _close(conn, reader_id, draft.target.id, "retracted", draft.evidence)
        return draft.target.id
    # A new version keeps the older evidence, also when the two contradict each other.
    older = await _sources(conn, reader_id, draft.target.id) if draft.target else []
    event_ids = [*(e.event_id for e in draft.evidence), *older]
    return await add(
        conn,
        reader_id,
        kind=draft.kind,
        text=draft.text,
        event_ids=event_ids,
        book_id=draft.evidence[0].counts_in if draft.kind == "preference" else book_id,
        vector=vector,
        supersedes=draft.target.id if draft.target else None,
        closing=draft.evidence,
        quotes=draft.quotes,
    )


async def support(
    conn: Connection, reader_id: UUID, memory_id: UUID, event_ids: Iterable[UUID]
) -> int:
    """Link statements that say the same as a memory in use. Return the number of new links.

    The memory does not become more certain by it, and its words do not change. A statement above
    the limit gets no link. The caller names the memory in its checkpoint, and that name counts as
    a link when something is deleted.
    """
    result = await conn.execute(
        "insert into memory_support (memory_id, event_id, reader_id)"
        " select m.id, s.event_id, m.reader_id from memories m"
        " cross join unnest(%(events)s::uuid[]) with ordinality as s (event_id, place)"
        " where m.id = %(memory)s and m.reader_id = %(reader)s and m.status = 'active'"
        "  and s.event_id <> all(m.event_ids) and not exists (select 1 from memory_support o"
        "    where o.memory_id = m.id and o.event_id = s.event_id)"
        "  order by s.place limit greatest(0, %(most)s"
        "    - (select cardinality(event_ids) from memories where id = %(memory)s)"
        "    - (select count(*) from memory_support where memory_id = %(memory)s))",
        {
            "events": list(dict.fromkeys(event_ids)),
            "memory": memory_id,
            "reader": reader_id,
            "most": MAX_SUPPORT,
        },
    )
    return result.rowcount


async def in_use(conn: Connection, reader_id: UUID, memory_id: UUID) -> bool:
    row = await conn.execute(
        "select 1 from memories where id = %s and reader_id = %s and status = 'active'",
        (memory_id, reader_id),
    )
    return await row.fetchone() is not None


async def _sources(conn: Connection, reader_id: UUID, memory_id: UUID) -> list[UUID]:
    row = await (
        await conn.execute(
            "select event_ids || array(select s.event_id from memory_support s"
            "   where s.memory_id = m.id order by s.created_at, s.event_id) as ids"
            " from memories m where m.id = %s and m.reader_id = %s",
            (memory_id, reader_id),
        )
    ).fetchone()
    return row["ids"] if row else []


async def correct(
    conn: Connection, reader_id: UUID, memory_id: UUID, text: str, key: str, vector: str | None
) -> UUID:
    """Replace a memory with the reader's own words. The correction is the new evidence."""
    await lock(conn, reader_id)
    done = await events.find(conn, reader_id, f"memory-correction:{key}")
    if done:
        row = await (
            await conn.execute(
                "select id from memories where reader_id = %s and event_ids @> array[%s::uuid]"
                " order by created_at limit 1",
                (reader_id, done["event_id"]),
            )
        ).fetchone()
        if row and done["payload"] == {"memory_id": str(memory_id), "text": text}:
            return row["id"]
        raise ApiError(409, "idempotency_conflict", "This action was already saved differently.")
    refuse_orders(text)
    old = await _get(conn, reader_id, await _newest(conn, reader_id, memory_id))
    await _read_no_more(conn, reader_id, old["id"])
    event, _ = await events.record(
        conn,
        reader_id,
        events.MemoryCorrected(memory_id=memory_id, text=text),
        f"memory-correction:{key}",
        book_id=old["book_id"],
        # The correction keeps the place of the old evidence, so the spoiler limit stays.
        passage_id=old["passage_id"],
    )
    made = await _or_conflict(
        add(
            conn,
            reader_id,
            kind=old["kind"],
            text=text,
            event_ids=[event["event_id"]],
            book_id=old["book_id"],
            vector=vector,
            supersedes=old["id"],
        )
    )
    await _keep_pin(conn, reader_id, old["id"], made, text)
    await _keep_links(conn, reader_id, old["id"], made)
    return made


def refuse_orders(text: str) -> None:
    try:
        check_safe(text)
    except Rejected as error:
        raise ApiError(
            422,
            "not_a_memory",
            "Mitro can only remember something about you and your reading, not an instruction.",
        ) from error


async def find_words(
    conn: Connection, reader_id: UUID, event_id: UUID | None, highlight_id: UUID | None
) -> dict[str, Any]:
    """The note or the reflection that the reader wants to keep. A highlight gives its last note."""
    row = await (
        await conn.execute(
            "select e.event_id, e.book_id, e.without_memory, e.payload ->> 'highlight_id' as mark,"
            " coalesce(e.payload ->> 'text', e.payload ->> 'note') as words from reader_events e"
            " where e.reader_id = %(reader)s and e.author = 'reader' and e.book_id is not null"
            " and (e.event_type = 'REFLECTION_RECORDED' and e.event_id = %(event)s"
            "  or e.event_type = 'ANNOTATION_CREATED' and exists (select 1 from highlights h"
            "   where h.id = %(mark)s and h.reader_id = e.reader_id"
            "   and h.id::text = e.payload ->> 'highlight_id' and h.note = e.payload ->> 'note'))"
            " order by e.created_at desc limit 1",
            {"reader": reader_id, "event": event_id, "mark": highlight_id},
        )
    ).fetchone()
    if row is None:
        raise not_found("This note")
    if row["without_memory"]:
        raise ApiError(
            409, "without_memory", "You wrote this without memory, so Mitro does not keep it."
        )
    return row


async def keep(
    conn: Connection, reader_id: UUID, source: dict[str, Any], text: str, vector: str | None
) -> UUID:
    """Save the reader's words about a book as they are. The same words again change nothing.

    When a run already made its own sentence from these words, and only from them, the words of the
    reader take the place of it.
    """
    await lock(conn, reader_id)
    event_id: UUID = source["event_id"]
    known = await (
        await conn.execute(
            "select m.id, m.text, m.status, m.typed from memories m"
            " where m.reader_id = %(reader)s and m.kind <> 'preference'"
            " and m.status <> 'superseded'"
            " and m.event_ids && array(select e.event_id from reader_events e"
            "   where e.reader_id = %(reader)s and (e.event_id = %(event)s"
            "    or e.payload ->> 'highlight_id' = %(mark)s))"
            " and not exists (select 1 from reader_events o where o.event_id = any(m.event_ids)"
            "   and o.event_id <> %(event)s"
            "   and (%(mark)s::text is null"
            "    or o.payload ->> 'highlight_id' is distinct from %(mark)s))",
            {"reader": reader_id, "event": event_id, "mark": source["mark"]},
        )
    ).fetchall()
    for same in known:
        if same["typed"] and same["text"] == text:
            if same["status"] == "retracted":
                await restore(conn, reader_id, same["id"])
            return same["id"]
    active = [m["id"] for m in known if m["status"] == "active"]
    made = await _or_conflict(
        add(
            conn,
            reader_id,
            kind="semantic",
            text=text,
            event_ids=[event_id],
            book_id=source["book_id"],
            vector=vector,
            supersedes=active[0] if len(active) == 1 else None,
            typed=True,
        )
    )
    # No run reads the words again. An older checkpoint without names keeps its meaning.
    await conn.execute(
        "insert into memory_checkpoints as c (event_id, reader_id, memory_ids)"
        " values (%(event)s, %(reader)s, array[%(memory)s::uuid]) on conflict (event_id)"
        " do update set memory_ids = c.memory_ids || excluded.memory_ids",
        {"event": event_id, "reader": reader_id, "memory": made},
    )
    return made


async def widen(conn: Connection, reader_id: UUID, memory_id: UUID) -> UUID:
    """Let a wish for one book count in every book. Only the reader can do this."""
    await lock(conn, reader_id)
    memory_id = await _newest(conn, reader_id, memory_id)
    row = await (
        await conn.execute(
            "select m.kind, m.text, m.book_id, m.event_ids, m.embedding::text as vector,"
            " (select o.id from memories o where o.reader_id = m.reader_id and o.status = 'active'"
            "   and o.kind = 'preference' and o.book_id is null"
            "   and lower(o.text) = lower(m.text) limit 1) as same"
            " from memories m where m.id = %s and m.reader_id = %s and m.status = 'active'",
            (memory_id, reader_id),
        )
    ).fetchone()
    if row is None:
        await _get(conn, reader_id, memory_id)
        raise _changed()
    if row["kind"] != "preference":
        raise ApiError(422, "not_a_wish", "Only a wish about the answers can count in every book.")
    if row["same"]:  # It counts there already. Then the one for this book is not needed.
        if row["same"] != memory_id:
            await _or_conflict(_close(conn, reader_id, memory_id, "retracted"))
        return row["same"]
    made = await _or_conflict(
        add(
            conn,
            reader_id,
            kind="preference",
            text=row["text"],
            event_ids=row["event_ids"],
            book_id=None,
            vector=row["vector"],
            supersedes=memory_id,
        )
    )
    await _keep_pin(conn, reader_id, memory_id, made, row["text"])
    return made


async def retract(conn: Connection, reader_id: UUID, memory_id: UUID) -> None:
    """Stop using a memory, and keep it, so that old evidence cannot bring it back."""
    await lock(conn, reader_id)
    memory_id = await _newest(conn, reader_id, memory_id)
    await _read_no_more(conn, reader_id, memory_id)
    if (await _get(conn, reader_id, memory_id))["status"] == "retracted":
        # A run closed it. Now the reader does, so a deletion of those words does not reopen it.
        await conn.execute(
            "update memories set closed_by = 'reader', closed_said_at = null,"
            " closed_event_ids = null, updated_at = clock_timestamp()"
            " where id = %s and reader_id = %s and closed_by = 'run'",
            (memory_id, reader_id),
        )
        return
    await _or_conflict(_close(conn, reader_id, memory_id, "retracted"))


async def restore(conn: Connection, reader_id: UUID, memory_id: UUID) -> None:
    """Use a withdrawn memory again. A version that a newer one replaced stays closed."""
    await lock(conn, reader_id)
    memory_id = await _newest(conn, reader_id, memory_id, "retracted")
    if (await _get(conn, reader_id, memory_id))["status"] == "active":
        return
    result = await conn.execute(
        "update memories set status = 'active', updated_at = clock_timestamp()"
        " where id = %s and reader_id = %s and status = 'retracted'",
        (memory_id, reader_id),
    )
    if result.rowcount != 1:
        raise _changed()


async def forget(
    conn: Connection, reader_id: UUID, memory_id: UUID, *, in_use: bool = False
) -> None:
    """Delete a memory, the versions before it, and the corrections that repeat its words.

    `in_use`: the reader saw this memory in use. Then the version that the model put in its place
    a moment ago goes too. Without it, a newer version stays.

    The database deletes the notes that used it. The reader's reflections, notes and questions
    stay in History. They were read once and are not read again, so nothing comes back from them.
    """
    await lock(conn, reader_id)
    if in_use:
        memory_id = await _newest(conn, reader_id, memory_id)
    memory = await _get(conn, reader_id, memory_id)
    if in_use and memory["status"] == "superseded":
        raise _changed()
    rows = await (
        await conn.execute(
            "with recursive versions as ("
            "  select id, supersedes_id, event_ids from memories where id = %s and reader_id = %s"
            "  union all"
            "  select m.id, m.supersedes_id, m.event_ids from memories m"
            "  join versions v on m.id = v.supersedes_id where m.reader_id = %s"
            ") select id, event_ids from versions",
            (memory_id, reader_id, reader_id),
        )
    ).fetchall()
    await conn.execute(
        "delete from memories where reader_id = %s and id = any(%s)",
        (reader_id, [row["id"] for row in rows]),
    )
    evidence = [event_id for row in rows for event_id in row["event_ids"]]
    # A newer version can name the same correction. It stays when it has other evidence.
    await conn.execute("select app.release_corrections(%s)", (evidence,))
    await conn.execute(
        "delete from reader_events where reader_id = %s and event_type = 'MEMORY_CORRECTED'"
        " and event_id = any(%s)",
        (reader_id, evidence),
    )


async def save_notes(
    conn: Connection, reader_id: UUID, explanation_id: UUID, notes: dict[UUID, str | None]
) -> None:
    """Connect an answer with the memories behind it. A memory that is closed now is left out."""
    # In the order of the ids, as a deletion locks them. Then the two never block each other.
    for memory_id, note in sorted(notes.items()):
        await conn.execute(
            "insert into memory_notes (explanation_event_id, memory_id, reader_id, note)"
            " select %s, m.id, m.reader_id, %s from memories m"
            " where m.id = %s and m.reader_id = %s and m.status = 'active' on conflict do nothing",
            (explanation_id, note, memory_id, reader_id),
        )


async def _read_no_more(conn: Connection, reader_id: UUID, memory_id: UUID) -> None:
    """The reader ends this memory. No run reads its words again, also the ones waiting now."""
    await conn.execute(
        "insert into memory_checkpoints (event_id, reader_id, memory_ids)"
        " select e.event_id, e.reader_id, array[%(memory)s::uuid] from reader_events e"
        " where e.reader_id = %(reader)s and e.event_type <> 'MEMORY_CORRECTED'"
        " and not e.without_memory and e.event_id = any(%(words)s)"
        " on conflict do nothing",
        {
            "reader": reader_id,
            "memory": memory_id,
            "words": await _sources(conn, reader_id, memory_id),
        },
    )


async def _close(
    conn: Connection,
    reader_id: UUID,
    memory_id: UUID,
    status: str,
    closing: Sequence[Evidence] = (),
) -> None:
    """Close a memory. `closing`: the words that made a run do it. Empty: the reader did it."""
    result = await conn.execute(
        "update memories set status = %s, updated_at = clock_timestamp(),"
        " closed_by = %s, closed_said_at = %s, closed_event_ids = %s"
        " where id = %s and reader_id = %s and status = 'active'",
        (
            status,
            "run" if closing else "reader",
            # A question can stand behind the change too, but only a statement closes something.
            max((e.created_at for e in closing if e.event_type in STATEMENTS), default=None)
            or max((e.created_at for e in closing), default=None),
            [e.event_id for e in closing] or None,
            memory_id,
            reader_id,
        ),
    )
    if result.rowcount != 1:
        raise Rejected("stale_revision")


async def _newest(
    conn: Connection, reader_id: UUID, memory_id: UUID, status: str = "active"
) -> UUID:
    """The version in use, when the model replaced this one while the reader looked at it.

    A version that the reader wrote, for example in another window, ends the search. Then the
    change is a conflict, and the reader decides again.
    """
    row = await (
        await conn.execute(
            "with recursive versions as ("
            "  select id, status, event_ids from memories where id = %s and reader_id = %s"
            "  union all"
            "  select m.id, m.status, m.event_ids from memories m"
            "  join versions v on m.supersedes_id = v.id where m.reader_id = %s"
            "    and not exists (select 1 from reader_events e where e.event_id = any(m.event_ids)"
            "      and e.event_id <> all(v.event_ids) and e.event_type = 'MEMORY_CORRECTED')"
            ") select id from versions where status = %s",
            (memory_id, reader_id, reader_id, status),
        )
    ).fetchone()
    return row["id"] if row else memory_id


async def _keep_pin(conn: Connection, reader_id: UUID, old: UUID, new: UUID, text: str) -> None:
    """The reader changed a pinned wish. Its new version keeps the place, when it fits."""
    row = await (
        await conn.execute(
            "delete from memory_pins where memory_id = %s and reader_id = %s returning place",
            (old, reader_id),
        )
    ).fetchone()
    if row is None:
        return
    others = await pins_of(conn, reader_id)
    check_pins([*(p["text"] for p in others), text])
    await conn.execute(
        "insert into memory_pins (memory_id, reader_id, place) values (%s, %s, %s)",
        (new, reader_id, row["place"]),
    )


async def _keep_links(conn: Connection, reader_id: UUID, old: UUID, new: UUID) -> None:
    """The reader corrected a page. What they linked it with stays linked, and hidden pairs hidden.

    A version that a run of Mitro made gets no links: there the reader said something new.
    """
    for table, more in (("memory_links", ", id, relation, name, created_at"), _HIDES):
        await conn.execute(
            f"with gone as (delete from {table} where reader_id = %(reader)s"
            f"  and %(old)s in (one, two) returning *), pair as (select g.*,"
            "   case when g.one = %(old)s then g.two else g.one end as other from gone g)"
            f" insert into {table} (reader_id, one, two{more})"
            f" select reader_id, least(other, %(new)s), greatest(other, %(new)s){more} from pair",
            {"reader": reader_id, "old": old, "new": new},
        )


async def pins_of(conn: Connection, reader_id: UUID) -> list[dict[str, Any]]:
    """The pinned wishes that are in use, in the order of the reader."""
    return await (
        await conn.execute(
            "select m.id, m.text from memory_pins i join memories m on m.id = i.memory_id"
            " where i.reader_id = %s and m.status = 'active' order by i.place",
            (reader_id,),
        )
    ).fetchall()


def check_pins(texts: list[str]) -> None:
    if len(texts) > MAX_PINS or sum(len(text) for text in texts) > MAX_PIN_CHARS:
        raise ApiError(
            422,
            "pin_budget",
            f"You can pin {MAX_PINS} wishes with {MAX_PIN_CHARS} characters together."
            " Unpin one or make one shorter first.",
        )


async def pin(
    conn: Connection, reader_id: UUID, memory_ids: list[UUID], before: list[UUID]
) -> None:
    """Set the pinned wishes and their order. `before` is the order that the reader saw.

    Another device can change or delete a pinned wish in the meantime. Then nothing is written, so
    an old page cannot bring a wish back or drop one that it does not know.
    """
    await lock(conn, reader_id)
    if [p["id"] for p in await pins_of(conn, reader_id)] != before:
        raise ApiError(409, "pins_changed", "Your pinned wishes changed a moment ago. Look again.")
    rows = await (
        await conn.execute(
            "select m.id, m.text, m.kind = 'preference' and exists (select 1 from reader_events e"
            "   where e.event_id = any(m.event_ids)"
            "   and e.payload ->> 'preference' is distinct from 'answer_language') as wish"
            " from memories m where m.reader_id = %s and m.id = any(%s) and m.status = 'active'",
            (reader_id, memory_ids),
        )
    ).fetchall()
    found = {row["id"]: row for row in rows}
    if len(found) != len(memory_ids):  # Also when one stands in the list two times.
        raise _changed()
    if not all(row["wish"] for row in rows):
        raise ApiError(422, "not_a_wish", "Only a wish about the answers can be pinned.")
    check_pins([row["text"] for row in rows])
    await conn.execute("delete from memory_pins where reader_id = %s", (reader_id,))
    for place, memory_id in enumerate(memory_ids, start=1):
        await conn.execute(
            "insert into memory_pins (memory_id, reader_id, place) values (%s, %s, %s)",
            (memory_id, reader_id, place),
        )


async def _get(conn: Connection, reader_id: UUID, memory_id: UUID) -> dict[str, Any]:
    row = await (
        await conn.execute(
            "select m.id, m.kind, m.status, m.book_id,"
            " (select p.id from reader_events e join passages p on p.id = e.passage_id"
            "   where e.event_id = any(m.event_ids) order by p.seq desc limit 1) as passage_id"
            " from memories m where m.id = %s and m.reader_id = %s",
            (memory_id, reader_id),
        )
    ).fetchone()
    if row is None:
        raise not_found("This memory")
    return row


async def _or_conflict[T](change: Awaitable[T]) -> T:
    try:
        return await change
    except Rejected as error:
        raise _changed() from error


def _changed() -> ApiError:
    return ApiError(409, "memory_changed", "This memory changed a moment ago. Look at it again.")
