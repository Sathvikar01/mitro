"""The reader event ledger: closed vocabulary, one payload schema for each type, idempotent.

`author` says who produced the content: the reader, a model, or the system that observed an
action. It is derived from the event type here and checked again by the database, so a caller
cannot store model output as something the reader said.
"""

from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter

from mitro.db import Connection
from mitro.errors import ApiError
from mitro.languages import Language

SCHEMA_VERSION = 1

NO_NUL = r"^[^\x00]*$"  # PostgreSQL cannot store this character.
Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000, pattern=NO_NUL)
]
IdempotencyKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9:_\-.]{8,200}$")]


class _Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BookImported(_Payload):
    event_type: Literal["BOOK_IMPORTED"] = "BOOK_IMPORTED"
    title: str
    format: Literal["epub", "pdf", "txt"]
    edition_hash: str
    passage_count: int


class SessionStarted(_Payload):
    event_type: Literal["READING_SESSION_STARTED"] = "READING_SESSION_STARTED"
    start_seq: int = Field(ge=1)


class SessionEnded(_Payload):
    event_type: Literal["READING_SESSION_ENDED"] = "READING_SESSION_ENDED"
    end_seq: int = Field(ge=1)
    reason: Literal["closed", "inactive"]
    started_at: str
    ended_at: str


class PositionUpdated(_Payload):
    event_type: Literal["READING_POSITION_UPDATED"] = "READING_POSITION_UPDATED"
    from_seq: int = Field(ge=1)
    to_seq: int = Field(ge=1)
    furthest_seq: int = Field(ge=1)
    movement: Literal["read", "jump", "marked_read"]


class PassageHighlighted(_Payload):
    event_type: Literal["PASSAGE_HIGHLIGHTED"] = "PASSAGE_HIGHLIGHTED"
    highlight_id: UUID
    quote: str
    start_offset: int
    end_offset: int


class AnnotationCreated(_Payload):
    event_type: Literal["ANNOTATION_CREATED"] = "ANNOTATION_CREATED"
    highlight_id: UUID
    note: Text


class QuestionAsked(_Payload):
    event_type: Literal["QUESTION_ASKED"] = "QUESTION_ASKED"
    question: Text
    answer_language: Language
    input_mode: Literal["text", "voice"]
    # Set when the reader pressed a ready-made button, so the words are not the reader's own.
    preset: Literal["explain", "translate"] | None = None
    selection: str | None = None
    transcript_event_id: UUID | None = None
    # The last passage that the answer can use: the reader's furthest place, or an earlier one that
    # the reader chose for this question.
    furthest_seq: int = Field(ge=1)


class VoiceTranscribed(_Payload):
    event_type: Literal["VOICE_TRANSCRIBED"] = "VOICE_TRANSCRIBED"
    transcript: Text
    detected_language: str | None
    language_probability: float | None
    model: str


class TranscriptCorrected(_Payload):
    event_type: Literal["TRANSCRIPT_CORRECTED"] = "TRANSCRIPT_CORRECTED"
    transcript_event_id: UUID
    original: Text
    corrected: Text


class Citation(_Payload):
    passage_id: UUID
    seq: int = Field(ge=1)
    chapter_title: str
    quote: str


class AnswerTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID  # Finds the calls in `model_calls`, with their cost, time and errors.
    route: str
    asks: Literal["book", "mine", "both"] | None  # None: no sign, so the model was not asked.
    steps: list[str]
    seen: list[int]  # `seq` of the passages that the model could see.


class ExplanationGenerated(_Payload):
    event_type: Literal["EXPLANATION_GENERATED"] = "EXPLANATION_GENERATED"
    question_event_id: UUID
    status: Literal["answered", "from_memory", "not_in_text", "declined_spoiler"]
    kind: Literal["explanation", "translation"]
    answer: Text
    answer_language: Language
    citations: list[Citation]
    model: str | None
    prompt_version: str
    attempts: int = Field(ge=0)
    # The reader's own earlier words next to the answer. Only ids, so a deletion reaches them.
    own_event_ids: list[UUID] = Field(default_factory=list)
    # How the answer was made. Only ids, numbers and names of steps, never words of the reader.
    trace: AnswerTrace | None = None


class ReflectionRecorded(_Payload):
    event_type: Literal["REFLECTION_RECORDED"] = "REFLECTION_RECORDED"
    text: Text
    transcript_event_id: UUID | None = None  # The transcript is deleted together with it.


class PreferenceStated(_Payload):
    event_type: Literal["PREFERENCE_STATED"] = "PREFERENCE_STATED"
    preference: Literal["answer_language", "in_own_words"]
    value: Text
    # Where a wish counts. Without it, in every book. A wish for one session never becomes a memory.
    scope: Literal["session", "book"] | None = None


class MemoryCorrected(_Payload):
    """The reader's own version of something that the companion remembered."""

    event_type: Literal["MEMORY_CORRECTED"] = "MEMORY_CORRECTED"
    memory_id: UUID
    text: Text


Payload = Annotated[
    BookImported
    | SessionStarted
    | SessionEnded
    | PositionUpdated
    | PassageHighlighted
    | AnnotationCreated
    | QuestionAsked
    | VoiceTranscribed
    | TranscriptCorrected
    | ExplanationGenerated
    | ReflectionRecorded
    | PreferenceStated
    | MemoryCorrected,
    Field(discriminator="event_type"),
]
payload_adapter: TypeAdapter[Payload] = TypeAdapter(Payload)

AUTHOR: dict[str, Literal["reader", "model", "system"]] = {
    "BOOK_IMPORTED": "reader",
    "READING_SESSION_STARTED": "system",
    "READING_SESSION_ENDED": "system",
    "READING_POSITION_UPDATED": "system",
    "PASSAGE_HIGHLIGHTED": "reader",
    "ANNOTATION_CREATED": "reader",
    "QUESTION_ASKED": "reader",
    "VOICE_TRANSCRIBED": "model",
    "TRANSCRIPT_CORRECTED": "reader",
    "EXPLANATION_GENERATED": "model",
    "REFLECTION_RECORDED": "reader",
    "PREFERENCE_STATED": "reader",
    "MEMORY_CORRECTED": "reader",
}


# The reader reads without memory, and this request says so. `mitro/auth.py` sets it.
without_memory: ContextVar[bool] = ContextVar("without_memory", default=False)


async def record(
    conn: Connection,
    reader_id: UUID,
    payload: Payload,
    idempotency_key: str,
    *,
    book_id: UUID | None = None,
    passage_id: UUID | None = None,
    session_id: UUID | None = None,
    keep_first: bool = False,
    at: datetime | None = None,
) -> tuple[dict[str, Any], bool]:
    """Append one event. Return (event, created).

    The same key with the same content returns the first event. The same key with different
    content is a client defect and is refused, so a retry can never replace history.
    `at` is only for the scripted sample, which tells of earlier days.
    `keep_first` is for model output, where two runs of one request differ by nature.
    A session that the reader deleted, or that is not theirs, is left out: the words still count.

    In a session without memory, the event carries that mark for good. A correction of a memory does
    not: there the reader changes what is kept.
    """
    body = payload.model_dump(mode="json", exclude={"event_type"})
    kind = payload.event_type
    row = await (
        await conn.execute(
            "insert into reader_events (reader_id, book_id, passage_id, session_id, event_type,"
            " author, payload, schema_version, idempotency_key, without_memory, created_at)"
            " values (%s, %s, %s, (select s.id from reading_sessions s where s.id = %s"
            "  and s.reader_id = %s and (%s::uuid is null or s.book_id = %s) for key share),"
            "  %s, %s, %s, %s, %s, %s and (%s or exists (select 1 from reading_sessions s"
            "   where s.id = %s and s.reader_id = %s and s.without_memory)),"
            "  coalesce(%s::timestamptz, now()))"
            " on conflict (reader_id, idempotency_key) do nothing returning *",
            (
                reader_id,
                book_id,
                passage_id,
                session_id,
                reader_id,
                book_id,
                book_id,
                kind,
                AUTHOR[kind],
                Jsonb(body),
                SCHEMA_VERSION,
                idempotency_key,
                kind != "MEMORY_CORRECTED",
                without_memory.get(),
                session_id,
                reader_id,
                at,
            ),
        )
    ).fetchone()
    if row:
        return row, True
    existing = await find(conn, reader_id, idempotency_key)
    if existing and keep_first and existing["event_type"] == kind:
        return existing, False
    if (
        existing is None
        or existing["event_type"] != kind
        or existing["payload"] != body
        or existing["book_id"] != book_id
    ):
        raise ApiError(409, "idempotency_conflict", "This action was already saved differently.")
    return existing, False


async def find(conn: Connection, reader_id: UUID, idempotency_key: str) -> dict[str, Any] | None:
    return await (
        await conn.execute(
            "select * from reader_events where reader_id = %s and idempotency_key = %s",
            (reader_id, idempotency_key),
        )
    ).fetchone()
