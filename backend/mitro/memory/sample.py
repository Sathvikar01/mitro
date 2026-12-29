"""The scripted history of "Try the sample". It fills an empty guest account and calls no model.

The thoughts are a script and not the reading of a person, so the account gets the mark
`is_synthetic`. The two answers are not a script: Mitro gave them to the same questions on
2026-12-25, see docs/reports/live-deployed-phase-2.json. Each memory is the exact text of one event,
as when a reader presses "Save", so no sentence here claims more than the sample reader wrote.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from mitro import events
from mitro.db import Connection
from mitro.errors import ApiError
from mitro.languages import Language
from mitro.memory import writer

CHARACTERS_A_MINUTE = 1000  # About 180 words.
ANSWERED_BY = "sarvam-105b-conversations"
ANSWERED_ON = "recorded-2026-12-25"  # Stands where an answer names its prompt.
WISH = "Short answers please, with an example from daily life."


@dataclass(frozen=True, slots=True)
class Asked:
    language: Language
    question: str
    answer: str
    quotes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Visit:
    """One reading session. It ends at the passage with the words of `place`."""

    days_ago: int
    book: str  # The start of the title.
    place: str
    thought: str | None = None
    marked: bool = False
    note: str | None = None
    asked: tuple[Asked, ...] = ()


# scripts/demo_history.py has the same thoughts and notes.
VISITS = (
    Visit(
        8,
        "Alice",
        "Down, down, down. Would the fall never come to an end?",
        "The slow fall down the well reminds me of waiting at a bus stand at night.",
        marked=True,
        note="Is she falling, or dreaming?",
        asked=(
            Asked(
                "en",
                "Why did Alice run after the rabbit?",
                "Alice ran after the rabbit because she was burning with curiosity. She had never"
                " before seen a rabbit with a waistcoat-pocket or a watch, which made her start to"
                " her feet.",
                (
                    "burning with curiosity, she ran across the field after it",
                    "she had never before seen a rabbit with either a waistcoat-pocket, or a watch"
                    " to take out of it",
                ),
            ),
            Asked(
                "hi",
                "खरगोश ने अपनी जेब से क्या निकाला?",
                "खरगोश ने अपनी वास्कॉट-पॉकेट से एक घड़ी निकाली। एलिस ने पहले कभी किसी खरगोश को वास्कॉट-पॉकेट"
                " या घड़ी के साथ नहीं देखा था। इसी बात से उसकी उत्सुकता बढ़ी और वह उसके पीछे दौड़ी।",
                ("the Rabbit actually took a watch out of its waistcoat-pocket",),
            ),
        ),
    ),
    Visit(
        6,
        "Alice",
        "the cause of this was the fan she was holding",
        "Some days I also feel smaller than I am, without knowing the reason.",
        marked=True,
    ),
    Visit(
        5,
        "The Home",
        "The feeling of shrinking, which I had about my own lack",
        "She feels small because of how she looks. My cousin says the same about herself.",
        marked=True,
        note="Compare with Alice and the fan.",
    ),
    Visit(3, "Alice", "One side will make you grow taller", marked=True),
    Visit(
        2,
        "Alice",
        "Just as she said this, she noticed that one of the trees had a door",
        "Now she plans her steps and gets into the garden. She learned from the first time.",
    ),
    Visit(
        1,
        "The Home",
        "The passage from the narrow to the larger world is stormy",
        "He gives her freedom and is still afraid of losing her. That looks honest to me.",
    ),
)


async def fill(conn: Connection, reader_id: UUID) -> None:
    """All of it, or nothing. It needs a connection from `writer_tx`."""
    # What the sample says is not what this visitor said, so their wish "without memory" is not
    # about it.
    events.without_memory.set(False)
    await writer.lock(conn, reader_id)  # Two presses at once: the second one finds a history.
    guest = await (await conn.execute("select app.mark_sample() as marked")).fetchone()
    if not guest or not guest["marked"]:
        raise ApiError(403, "guests_only", "The sample is only for a visitor without an account.")
    if await _has_history(conn, reader_id):
        raise ApiError(409, "not_empty", "You already have a reading history here.")
    now = datetime.now(UTC)
    places: dict[UUID, dict[str, Any]] = {}
    for visit in VISITS:
        await _read(conn, reader_id, visit, now, places)
    for passage in places.values():
        await conn.execute(
            "insert into reading_progress (reader_id, book_id, current_passage_id, current_seq,"
            " furthest_seq, updated_at) values (%s, %s, %s, %s, %s, %s)",
            (
                reader_id,
                passage["book_id"],
                passage["id"],
                passage["seq"],
                passage["seq"],
                passage["read_at"],
            ),
        )
    wish, _ = await events.record(
        conn,
        reader_id,
        events.PreferenceStated(preference="in_own_words", value=WISH),
        "sample:wish",
        at=now - timedelta(days=1),
    )
    await writer.add(
        conn,
        reader_id,
        kind="preference",
        text=WISH,
        event_ids=[wish["event_id"]],
        book_id=None,
        vector=None,
    )
    # No later run reads the script again: that would cost money and make more memories of it.
    await conn.execute(
        "insert into memory_checkpoints (event_id, reader_id, memory_ids)"
        " select e.event_id, e.reader_id, array(select m.id from memories m"
        "   where m.reader_id = e.reader_id and m.event_ids @> array[e.event_id])"
        " from reader_events e where e.reader_id = %s and e.author = 'reader'"
        " on conflict do nothing",
        (reader_id,),
    )
    # And no review compares these memories: one look for each book, and one across the books.
    await conn.execute(
        "insert into memory_reviews (reader_id, book_id, prompt_version, status, read_ids,"
        "   finished_at)"
        " select %(reader)s, look.book_id, 'sample', 'done', array_agg(m.id), clock_timestamp()"
        " from (select distinct book_id from memories where reader_id = %(reader)s"
        "   and book_id is not null union all select null) look"
        " join memories m on m.reader_id = %(reader)s"
        "   and m.book_id = coalesce(look.book_id, m.book_id)"
        " group by look.book_id",
        {"reader": reader_id},
    )


async def _has_history(conn: Connection, reader_id: UUID) -> bool:
    """The choice of a language is a setting. History does not show it, so it does not count."""
    row = await (
        await conn.execute(
            "select exists (select 1 from reader_events where reader_id = %(reader)s"
            "   and payload ->> 'preference' is distinct from 'answer_language')"
            " or exists (select 1 from reading_progress where reader_id = %(reader)s)"
            " or exists (select 1 from reading_sessions where reader_id = %(reader)s)"
            " or exists (select 1 from highlights where reader_id = %(reader)s)"
            " or exists (select 1 from memories where reader_id = %(reader)s) as found",
            {"reader": reader_id},
        )
    ).fetchone()
    return bool(row and row["found"])


async def _find(conn: Connection, title: str, words: str) -> dict[str, Any]:
    """The first passage of a shared book that has these words."""
    row = await (
        await conn.execute(
            "select p.id, p.book_id, p.seq, p.content, c.title as chapter_title from passages p"
            " join books b on b.id = p.book_id join chapters c on c.id = p.chapter_id"
            " where b.owner_id is null and starts_with(b.title, %s) and strpos(p.content, %s) > 0"
            " order by b.created_at, b.id, p.seq limit 1",
            (title, words),
        )
    ).fetchone()
    if row is None:
        raise ApiError(503, "no_sample", "The sample is not available now. Open a book instead.")
    return row


async def _read(
    conn: Connection,
    reader_id: UUID,
    visit: Visit,
    now: datetime,
    places: dict[UUID, dict[str, Any]],
) -> None:
    passage = await _find(conn, visit.book, visit.place)
    book_id, seq = passage["book_id"], passage["seq"]
    start = places[book_id]["seq"] if book_id in places else 1
    size = await (
        await conn.execute(
            "select sum(char_length(content))::int as characters from passages"
            " where book_id = %s and seq between %s and %s",
            (book_id, start, seq),
        )
    ).fetchone()
    assert size is not None
    # Two hours before this time of the day, so that the last session is over in each case.
    began = now - timedelta(days=visit.days_ago, hours=2)
    ended = began + timedelta(minutes=max(5, round(size["characters"] / CHARACTERS_A_MINUTE)))
    places[book_id] = {**passage, "read_at": ended}
    session_id = uuid.uuid4()
    await conn.execute(
        "insert into reading_sessions (id, reader_id, book_id, started_at, last_activity_at,"
        " ended_at, end_reason, start_seq, end_seq) values (%s, %s, %s, %s, %s, %s, 'closed',"
        " %s, %s)",
        (session_id, reader_id, book_id, began, ended, ended, start, seq),
    )

    async def record(
        payload: events.Payload, key: str, at: datetime, passage_id: UUID | None = passage["id"]
    ) -> UUID:
        event, _ = await events.record(
            conn,
            reader_id,
            payload,
            key,
            book_id=book_id,
            passage_id=passage_id,
            session_id=session_id,
            at=at,
        )
        return event["event_id"]

    first = f"session:{session_id}"
    await record(events.SessionStarted(start_seq=start), f"{first}:start", began, None)
    await record(
        events.PositionUpdated(from_seq=start, to_seq=seq, furthest_seq=seq, movement="read"),
        f"position:{session_id}",
        ended,
    )
    minute = timedelta(minutes=1)
    for asked in visit.asked:
        await _ask(conn, visit.book, asked, seq, record, ended - 3 * minute)
    if visit.marked:
        mark = await _mark(conn, reader_id, visit, passage, ended - 2 * minute, record)
        if visit.note:
            await _keep(conn, reader_id, None, mark)
    if visit.thought:
        thought = events.ReflectionRecorded(text=visit.thought)
        said = await record(thought, f"statement:{session_id}", ended - minute)
        await _keep(conn, reader_id, said, None)
    await record(
        events.SessionEnded(
            end_seq=seq,
            reason="closed",
            started_at=began.isoformat(),
            ended_at=ended.isoformat(),
        ),
        f"{first}:end",
        ended,
        None,
    )


async def _mark(
    conn: Connection,
    reader_id: UUID,
    visit: Visit,
    passage: dict[str, Any],
    at: datetime,
    record: Any,
) -> UUID:
    mark = uuid.uuid4()
    start = passage["content"].index(visit.place)
    end = start + len(visit.place)
    await conn.execute(
        "insert into highlights (id, reader_id, book_id, passage_id, start_offset, end_offset,"
        " quote, note, created_at, updated_at) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            mark,
            reader_id,
            passage["book_id"],
            passage["id"],
            start,
            end,
            visit.place,
            visit.note,
            at,
            at,
        ),
    )
    await record(
        events.PassageHighlighted(
            highlight_id=mark, quote=visit.place, start_offset=start, end_offset=end
        ),
        f"highlight:{mark}",
        at,
    )
    if visit.note:
        await record(
            events.AnnotationCreated(highlight_id=mark, note=visit.note), f"note:{mark}:1", at
        )
    return mark


async def _ask(
    conn: Connection, book: str, asked: Asked, furthest: int, record: Any, at: datetime
) -> None:
    question = await record(
        events.QuestionAsked(
            question=asked.question,
            answer_language=asked.language,
            input_mode="text",
            furthest_seq=furthest,
        ),
        f"question:{uuid.uuid4()}",
        at,
        None,
    )
    sources = [(await _find(conn, book, quote), quote) for quote in asked.quotes]
    await record(
        events.ExplanationGenerated(
            question_event_id=question,
            status="answered",
            kind="explanation",
            answer=asked.answer,
            answer_language=asked.language,
            citations=[
                events.Citation(
                    passage_id=source["id"],
                    seq=source["seq"],
                    chapter_title=source["chapter_title"],
                    quote=quote,
                )
                for source, quote in sources
            ],
            model=ANSWERED_BY,
            prompt_version=ANSWERED_ON,
            attempts=0,  # Nothing was asked for this account.
        ),
        f"explanation:{question}",
        at + timedelta(seconds=2),
        sources[0][0]["id"],
    )


async def _keep(
    conn: Connection, reader_id: UUID, event_id: UUID | None, highlight_id: UUID | None
) -> None:
    """As when the reader saves these words. Without a vector, the words themselves find it."""
    source = await writer.find_words(conn, reader_id, event_id, highlight_id)
    await writer.keep(conn, reader_id, source, source["words"], None)
