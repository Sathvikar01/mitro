"""HTTP routes. Each route checks its input, opens one reader transaction and calls a module."""

from __future__ import annotations

from typing import Annotated, Any, Literal, Self
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, File, Form, Query, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from mitro import events
from mitro.ai import answers, compare, speech, word
from mitro.alerts import live_problems
from mitro.auth import Reader, need_account
from mitro.companion import settings as companion
from mitro.errors import ApiError
from mitro.events import NO_NUL, IdempotencyKey, Text
from mitro.languages import CODES, Language
from mitro.memory import archive, center, links, sample, wishes, writer
from mitro.memory.gate import Kind
from mitro.paging import PAGE
from mitro.reading import books, highlights, history, progress

router = APIRouter(prefix="/api/v1")

QuestionText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=600, pattern=NO_NUL)
]


# The start of a page in a long list: the time and the id of the last row before it.
Mark = Annotated[str, Query(max_length=100, pattern=NO_NUL)]


# "Only up to here": the last passage of the open book that the reader wants to know about.
UpTo = Annotated[int | None, Query(ge=1)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProfileUpdate(_Body):
    display_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=80, pattern=NO_NUL)]
        | None
    ) = None
    history_consent: bool | None = None


class SessionStart(_Body):
    session_id: UUID
    without_memory: bool = False


class PositionUpdate(_Body):
    passage_id: UUID
    movement: progress.Movement
    session_id: UUID | None = None
    idempotency_key: IdempotencyKey


class SelectionBody(_Body):
    passage_id: UUID
    start_offset: int = Field(ge=0)
    end_offset: int = Field(ge=1)


class WordBody(SelectionBody):
    language: Language


class HighlightCreate(SelectionBody):
    id: UUID
    note: Text | None = None
    session_id: UUID | None = None


class NoteUpdate(_Body):
    note: Text
    session_id: UUID | None = None


class QuestionBody(_Body):
    question: QuestionText
    answer_language: Language
    input_mode: Literal["text", "voice"] = "text"
    selections: list[SelectionBody] = Field(default_factory=list, max_length=6)
    preset: Literal["explain", "translate"] | None = None
    # "Only up to here": the reader went back and wants an answer from this part of the book.
    up_to_seq: Annotated[int, Field(ge=1)] | None = None
    transcript_event_id: UUID | None = None
    session_id: UUID | None = None
    idempotency_key: IdempotencyKey


class WordsToKeep(_Body):
    """A reflection by its event, or the note of a highlight."""

    event_id: UUID | None = None
    highlight_id: UUID | None = None
    text: Annotated[str, StringConstraints(max_length=4000, pattern=NO_NUL)] | None = None

    @model_validator(mode="after")
    def one_source(self) -> Self:
        if (self.event_id is None) == (self.highlight_id is None):
            raise ValueError("name one note or one reflection")
        return self


class StatementBody(_Body):
    """The only events a client may write directly: words that the reader states."""

    statement: Annotated[
        events.ReflectionRecorded | events.PreferenceStated, Field(discriminator="event_type")
    ]
    book_id: UUID | None = None
    passage_id: UUID | None = None
    session_id: UUID | None = None
    idempotency_key: IdempotencyKey


class TwoPages(_Body):
    one: UUID
    two: UUID


class LinkBody(TwoPages):
    relation: links.Relation
    name: Annotated[
        str | None, StringConstraints(strip_whitespace=True, max_length=60, pattern=NO_NUL)
    ] = None


class ArchiveBody(_Body):
    book_ids: Annotated[list[UUID], Field(max_length=1000)]
    without_book: bool = False
    up_to: archive.UpTo = "read"


class ComparisonBody(_Body):
    question: QuestionText
    with_book: UUID
    up_to_seq: Annotated[int, Field(ge=1)] | None = None


class PinnedWishes(_Body):
    """The whole order, first one first, and the order that the reader saw before."""

    memory_ids: list[UUID] = Field(max_length=20)
    before: list[UUID] = Field(max_length=20)


class MemoryCorrection(_Body):
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=400, pattern=NO_NUL)
    ]
    idempotency_key: IdempotencyKey


@router.get("/health")
async def health(request: Request) -> dict[str, str]:
    async with request.app.state.db.pool.connection() as conn:
        await conn.execute("select 1")
    return {"status": "ok"}


@router.get("/status")
async def live_status(request: Request) -> dict[str, list[str]]:
    state = request.app.state
    return {"problems": await live_problems(state.db, state.settings.daily_spend_limit_inr)}


@router.get("/me")
async def read_me(request: Request, reader: Reader) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        row = await (
            await conn.execute(
                "select *, app.is_guest() as is_guest from profiles where id = %s", (reader,)
            )
        ).fetchone()
    if row is None:
        raise ApiError(403, "no_profile", "This account has no reader profile.")
    return row


@router.patch("/me")
async def update_me(request: Request, reader: Reader, body: ProfileUpdate) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        if body.display_name is not None:
            await conn.execute(
                "update profiles set display_name = %s, updated_at = now() where id = %s",
                (body.display_name or None, reader),
            )
        if body.history_consent is not None:
            await conn.execute(
                "update profiles set history_consent_at = case when %s then"
                " coalesce(history_consent_at, now()) end, updated_at = now() where id = %s",
                (body.history_consent, reader),
            )
    return await read_me(request, reader)


@router.delete("/me", status_code=204)
async def delete_me(request: Request, reader: Reader) -> None:
    """Delete the account, the books that the reader added, and everything else about them."""
    async with request.app.state.db.reader_tx(reader) as conn:
        await conn.execute("select app.delete_reader()")


@router.post("/sample", status_code=204)
async def fill_sample(request: Request, reader: Reader) -> None:
    """Give an empty guest account a scripted history. No model is called."""
    async with request.app.state.db.writer_tx(reader) as conn:
        await sample.fill(conn, reader)


@router.get("/books")
async def list_books(request: Request, reader: Reader) -> list[dict[str, Any]]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await books.list_books(conn, reader)


@router.post("/books", status_code=201)
async def import_book(
    request: Request, response: Response, reader: Reader, file: Annotated[UploadFile, File()]
) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        await need_account(conn, "Create a free account to add your own books.")
    limit = request.app.state.settings.max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise ApiError(413, "too_large", f"The file is larger than {limit // 1024 // 1024} MB.")
    state = request.app.state
    book, created = await books.import_book(
        state.db, state.sarvam, reader, data, file.filename or "book"
    )
    response.status_code = 201 if created else 200
    return {"book": book, "created": created}


@router.get("/books/{book_id}")
async def read_book(request: Request, reader: Reader, book_id: UUID) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        book = await books.get_book(conn, reader, book_id)
        return {**book, "chapters": await books.list_chapters(conn, book_id)}


@router.delete("/books/{book_id}", status_code=204)
async def remove_book(request: Request, reader: Reader, book_id: UUID) -> None:
    async with request.app.state.db.reader_tx(reader) as conn:
        await books.delete_book(conn, reader, book_id)


@router.get("/books/{book_id}/chapters/{ordinal}")
async def read_chapter(
    request: Request, reader: Reader, book_id: UUID, ordinal: int
) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await books.get_chapter(conn, book_id, ordinal)


@router.get("/books/{book_id}/search")
async def search_book(
    request: Request,
    reader: Reader,
    book_id: UUID,
    q: Annotated[str, Query(min_length=2, max_length=200, pattern=NO_NUL)],
) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        book = await books.get_book(conn, reader, book_id)
        limit = book["furthest_seq"] or 0
        return {"up_to_seq": limit, "results": await books.search_book(conn, book_id, q, limit)}


@router.post("/books/{book_id}/sessions")
async def start_session(
    request: Request, reader: Reader, book_id: UUID, body: SessionStart
) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        await books.get_book(conn, reader, book_id)
        return await progress.start_session(
            conn, reader, book_id, body.session_id, without_memory=body.without_memory
        )


@router.post("/sessions/{session_id}/end")
async def end_session(
    request: Request, reader: Reader, session_id: UUID, background: BackgroundTasks
) -> dict[str, Any]:
    state = request.app.state
    async with state.db.reader_tx(reader) as conn:
        session = await progress.end_session(conn, reader, session_id, reason="closed")
    # The end is saved. If this part is cut off, the next visit continues it.
    result = await center.catch_up(state.db, state.sarvam, reader)
    if result.outcome in ("done", "idle"):
        background.add_task(center.look_back, state.db, state.sarvam, reader)
    return session


@router.get("/sessions/{session_id}/wishes")
async def read_session_wishes(
    request: Request, reader: Reader, session_id: UUID
) -> list[dict[str, Any]]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await wishes.of_session(conn, reader, session_id)


@router.put("/books/{book_id}/progress")
async def update_position(
    request: Request, reader: Reader, book_id: UUID, body: PositionUpdate
) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await progress.update_position(
            conn,
            reader,
            book_id,
            passage_id=body.passage_id,
            movement=body.movement,
            session_id=body.session_id,
            key=body.idempotency_key,
        )


@router.get("/books/{book_id}/highlights")
async def list_highlights(
    request: Request,
    reader: Reader,
    book_id: UUID,
    chapter: Annotated[int | None, Query(ge=1)] = None,
) -> list[dict[str, Any]]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await highlights.list_highlights(conn, reader, book_id, chapter)


@router.get("/books/{book_id}/questions")
async def list_questions(
    request: Request, reader: Reader, book_id: UUID, chapter: Annotated[int, Query(ge=1)]
) -> list[dict[str, Any]]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await history.questions_of_chapter(conn, reader, book_id, chapter)


@router.post("/books/{book_id}/highlights", status_code=201)
async def create_highlight(
    request: Request, reader: Reader, book_id: UUID, body: HighlightCreate
) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await highlights.create_highlight(
            conn,
            reader,
            book_id,
            highlight_id=body.id,
            passage_id=body.passage_id,
            start=body.start_offset,
            end=body.end_offset,
            note=body.note,
            session_id=body.session_id,
        )


@router.patch("/highlights/{highlight_id}")
async def update_note(
    request: Request, reader: Reader, highlight_id: UUID, body: NoteUpdate
) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await highlights.set_note(conn, reader, highlight_id, body.note, body.session_id)


@router.delete("/highlights/{highlight_id}", status_code=204)
async def delete_highlight(request: Request, reader: Reader, highlight_id: UUID) -> None:
    async with request.app.state.db.reader_tx(reader) as conn:
        await highlights.delete_highlight(conn, reader, highlight_id)


@router.post("/books/{book_id}/questions")
async def ask(
    request: Request, reader: Reader, book_id: UUID, body: QuestionBody
) -> dict[str, Any]:
    state = request.app.state
    question = answers.Question(
        text=body.question,
        answer_language=body.answer_language,
        input_mode=body.input_mode,
        selections=[answers.Selection(**s.model_dump()) for s in body.selections],
        preset=body.preset,
        up_to_seq=body.up_to_seq,
        transcript_event_id=body.transcript_event_id,
        session_id=body.session_id,
        key=body.idempotency_key,
    )
    return await answers.answer_question(state.db, state.sarvam, reader, book_id, question)


@router.post("/books/{book_id}/words")
async def explain_word(
    request: Request, reader: Reader, book_id: UUID, body: WordBody
) -> dict[str, Any]:
    state = request.app.state
    return await word.explain_word(state.db, state.sarvam, reader, book_id, **body.model_dump())


@router.post("/books/{book_id}/comparison")
async def compare_books(
    request: Request, reader: Reader, book_id: UUID, body: ComparisonBody
) -> dict[str, Any]:
    state = request.app.state
    return await compare.compare(state.db, state.sarvam, reader, book_id, **body.model_dump())


@router.post("/books/{book_id}/transcriptions")
async def transcribe(
    request: Request,
    reader: Reader,
    book_id: UUID,
    audio: Annotated[UploadFile, File()],
    seconds: Annotated[float, Form(gt=0, le=60)],
    idempotency_key: Annotated[IdempotencyKey, Form()],
    language: Annotated[Language | None, Form()] = None,
    session_id: Annotated[UUID | None, Form()] = None,
) -> dict[str, Any]:
    state = request.app.state
    data = await audio.read(state.settings.max_audio_bytes + 1)
    if len(data) > state.settings.max_audio_bytes:
        raise ApiError(413, "audio_length", "Record a question of up to 30 seconds.")
    return await speech.transcribe(
        state.db,
        state.sarvam,
        reader,
        book_id=book_id,
        session_id=session_id,
        audio=data,
        mime=audio.content_type or "",
        seconds=seconds,
        hint=language,
        key=idempotency_key,
    )


@router.post("/explanations/{event_id}/audio")
async def speak(request: Request, reader: Reader, event_id: UUID) -> Response:
    state = request.app.state
    audio = await speech.speak_explanation(state.db, state.sarvam, reader, event_id)
    return Response(audio, media_type="audio/mpeg", headers={"cache-control": "private, no-store"})


@router.post("/statements", status_code=201)
async def state_something(request: Request, reader: Reader, body: StatementBody) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        if body.book_id:
            await books.get_book(conn, reader, body.book_id)
        if body.passage_id:
            await books.check_passage(conn, body.passage_id, body.book_id)
        statement = body.statement
        if isinstance(statement, events.PreferenceStated) and statement.scope:
            await wishes.check_scope(conn, reader, statement, body.book_id, body.session_id)
        if isinstance(statement, events.PreferenceStated) and (
            statement.preference == "answer_language"
        ):
            if statement.value not in CODES:
                raise ApiError(422, "bad_language", "Choose a language from the list.")
            await conn.execute(
                "update profiles set answer_language = %s, updated_at = now() where id = %s",
                (statement.value, reader),
            )
        event, _ = await events.record(
            conn,
            reader,
            statement,
            f"statement:{body.idempotency_key}",
            book_id=body.book_id,
            passage_id=body.passage_id,
            session_id=body.session_id,
        )
        return event


@router.get("/history")
async def read_history(
    request: Request,
    reader: Reader,
    type: history.EntryType | None = None,
    before: Mark | None = None,
    limit: Annotated[int, Query(ge=1, le=PAGE)] = PAGE,
) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await history.get_history(conn, reader, type, before, limit)


@router.delete("/history", status_code=204)
async def delete_history(request: Request, reader: Reader, book_id: UUID | None = None) -> None:
    async with request.app.state.db.reader_tx(reader) as conn:
        await history.delete_history(conn, reader, book_id)


@router.delete("/events/{event_id}", status_code=204)
async def delete_event(request: Request, reader: Reader, event_id: UUID) -> None:
    async with request.app.state.db.reader_tx(reader) as conn:
        await history.delete_event(conn, reader, event_id)


@router.get("/memories")
async def list_memories(
    request: Request,
    reader: Reader,
    part: center.Part | None = None,
    book_id: UUID | None = None,
    q: Annotated[str, Query(max_length=100, pattern=NO_NUL)] = "",
    kind: Kind | None = None,
    in_use: bool | None = None,
    here: UUID | None = None,
    up_to_seq: UpTo = None,
    before: Mark | None = None,
    limit: Annotated[int, Query(ge=1, le=PAGE)] = PAGE,
) -> list[dict[str, Any]]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await center.list_memories(
            conn,
            reader,
            part=part,
            book_id=book_id,
            words=q,
            kind=kind,
            in_use=in_use,
            here=here,
            up_to_seq=up_to_seq,
            before=before,
            limit=limit,
        )


@router.get("/memories/books")
async def list_memory_books(request: Request, reader: Reader) -> list[dict[str, Any]]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await center.books_with_pages(conn, reader)


@router.get("/memories/archive")
async def preview_archive(
    request: Request, reader: Reader, up_to: archive.UpTo = "read"
) -> list[dict[str, Any]]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await archive.preview(conn, reader, up_to)


@router.post("/memories/archive")
async def download_archive(request: Request, reader: Reader, body: ArchiveBody) -> Response:
    state = request.app.state
    async with state.db.reader_tx(reader) as conn:
        prefs = await companion.get_settings(conn, reader)
        made = await archive.build(
            conn,
            reader,
            **body.model_dump(),
            zone=companion.zone(prefs["timezone"]),
            app_url=state.settings.app_url,
        )
    return Response(
        made, media_type="application/zip", headers={"cache-control": "private, no-store"}
    )


@router.get("/memories/{memory_id}")
async def read_memory(request: Request, reader: Reader, memory_id: UUID) -> dict[str, Any]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await center.one_memory(conn, reader, memory_id)


@router.get("/memories/{memory_id}/near")
async def read_near_memories(
    request: Request, reader: Reader, memory_id: UUID
) -> list[dict[str, Any]]:
    async with request.app.state.db.reader_tx(reader) as conn:
        await center.one_memory(conn, reader, memory_id)
        return await links.near(conn, reader, memory_id)


@router.get("/memory-links")
async def read_links(request: Request, reader: Reader) -> list[dict[str, Any]]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await links.all_links(conn, reader)


@router.post("/memory-links", status_code=201)
async def connect_memories(request: Request, reader: Reader, body: LinkBody) -> dict[str, Any]:
    async with request.app.state.db.writer_tx(reader) as conn:
        made = await links.connect(conn, reader, body.one, body.two, body.relation, body.name)
        return {"id": made}


@router.put("/memory-links/hidden", status_code=204)
async def hide_link(request: Request, reader: Reader, body: TwoPages) -> None:
    async with request.app.state.db.writer_tx(reader) as conn:
        await links.hide(conn, reader, body.one, body.two)


@router.delete("/memory-links/{link_id}", status_code=204)
async def disconnect_memories(request: Request, reader: Reader, link_id: UUID) -> None:
    async with request.app.state.db.writer_tx(reader) as conn:
        await links.disconnect(conn, reader, link_id)


@router.get("/memories/{memory_id}/versions")
async def read_versions(
    request: Request,
    reader: Reader,
    memory_id: UUID,
    here: UUID | None = None,
    up_to_seq: UpTo = None,
) -> list[dict[str, Any]]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await center.versions_of(conn, reader, memory_id, here, up_to_seq)


@router.put("/memories/pins", status_code=204)
async def pin_memories(request: Request, reader: Reader, body: PinnedWishes) -> None:
    async with request.app.state.db.writer_tx(reader) as conn:
        await writer.pin(conn, reader, body.memory_ids, body.before)


@router.post("/memories/consolidation")
async def catch_up(request: Request, reader: Reader, background: BackgroundTasks) -> dict[str, Any]:
    """Read finished sessions that are not read yet. Calling it again changes nothing."""
    state = request.app.state
    result = await center.catch_up(state.db, state.sarvam, reader)
    # The app asks for this when a reader comes back. While words still wait, it is too early.
    if result.outcome in ("done", "idle"):
        background.add_task(center.look_back, state.db, state.sarvam, reader)
    return {"outcome": result.outcome, "events": result.events, "accepted": result.accepted}


@router.post("/memories")
async def keep_words(request: Request, reader: Reader, body: WordsToKeep) -> dict[str, Any]:
    """The reader saves their own words as a memory. The same words again give the same memory."""
    state = request.app.state
    kept = await center.keep(state.db, state.sarvam, reader, **body.model_dump())
    async with state.db.reader_tx(reader) as conn:
        return await center.one_memory(conn, reader, kept)


@router.post("/memories/{memory_id}/correction")
async def correct_memory(
    request: Request, reader: Reader, memory_id: UUID, body: MemoryCorrection
) -> dict[str, Any]:
    state = request.app.state
    new_id = await center.correct(
        state.db, state.sarvam, reader, memory_id, body.text, body.idempotency_key
    )
    return {"id": new_id}


@router.post("/memories/{memory_id}/retraction", status_code=204)
async def retract_memory(request: Request, reader: Reader, memory_id: UUID) -> None:
    async with request.app.state.db.writer_tx(reader) as conn:
        await writer.retract(conn, reader, memory_id)


@router.post("/memories/{memory_id}/every-book", status_code=201)
async def widen_memory(request: Request, reader: Reader, memory_id: UUID) -> dict[str, Any]:
    async with request.app.state.db.writer_tx(reader) as conn:
        return {"id": await writer.widen(conn, reader, memory_id)}


@router.post("/memories/{memory_id}/restoration", status_code=204)
async def restore_memory(request: Request, reader: Reader, memory_id: UUID) -> None:
    async with request.app.state.db.writer_tx(reader) as conn:
        await writer.restore(conn, reader, memory_id)


@router.delete("/memories/{memory_id}", status_code=204)
async def delete_memory(
    request: Request, reader: Reader, memory_id: UUID, in_use: bool = False
) -> None:
    """`in_use`: the reader saw this memory in use, so a version that replaced it goes too."""
    async with request.app.state.db.writer_tx(reader) as conn:
        await writer.forget(conn, reader, memory_id, in_use=in_use)


@router.get("/usage")
async def read_usage(request: Request, reader: Reader) -> list[dict[str, Any]]:
    async with request.app.state.db.reader_tx(reader) as conn:
        return await history.get_usage(conn, reader)
