"""Voice in and out. The audio itself is never stored, only the transcript."""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

from mitro import events
from mitro.ai.answers import enforce_limits
from mitro.ai.sarvam import CallLog, SarvamClient, SarvamError
from mitro.ai.validation import MAX_ANSWER_CHARS
from mitro.db import Database
from mitro.errors import ApiError, not_found
from mitro.memory.own_words import notes_of
from mitro.reading.books import get_book

MAX_SECONDS = 30.0
AUDIO_TYPES = frozenset(
    ("audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/wav", "audio/x-wav", "audio/aac")
)
_SHORT = {"en-IN": "en", "kn-IN": "kn", "hi-IN": "hi"}


async def transcribe(
    db: Database,
    sarvam: SarvamClient,
    reader_id: UUID,
    *,
    book_id: UUID,
    session_id: UUID | None,
    audio: bytes,
    mime: str,
    seconds: float,
    hint: str | None,
    key: str,
) -> dict[str, Any]:
    mime = mime.split(";")[0].strip().lower()
    if mime not in AUDIO_TYPES:
        raise ApiError(415, "audio_type", "This recording type is not supported.")
    if not audio or not 0 < seconds <= MAX_SECONDS:
        raise ApiError(422, "audio_length", "Record a question of up to 30 seconds.")
    async with db.reader_tx(reader_id) as conn:
        await get_book(conn, reader_id, book_id)
        earlier = await events.find(conn, reader_id, f"voice:{key}")
        if earlier:
            return _transcript(earlier)
        await enforce_limits(conn, reader_id, sarvam)
    log = CallLog()
    failure: SarvamError | None = None
    try:
        result = await sarvam.transcribe(audio, mime, seconds, log, hint=hint)
    except SarvamError as error:
        failure = error
    async with db.reader_tx(reader_id) as conn:
        await log.save(conn, reader_id)
        if failure is None:
            event, _ = await events.record(
                conn,
                reader_id,
                events.VoiceTranscribed(
                    transcript=result.text[:4000],
                    detected_language=result.language,
                    language_probability=result.probability,
                    model=sarvam.settings.stt_model,
                ),
                f"voice:{key}",
                book_id=book_id,
                session_id=session_id,
                keep_first=True,
            )
            return _transcript(event)
    if failure.code == "no_speech":
        raise ApiError(422, "no_speech", "No speech was heard. Try again, or type the question.")
    raise ApiError(503, "speech_unavailable", "Voice is not available now. Type your question.")


def _transcript(event: dict[str, Any]) -> dict[str, Any]:
    payload = event["payload"]
    return {
        "transcript_event_id": event["event_id"],
        "transcript": payload["transcript"],
        "detected_language": _SHORT.get(payload["detected_language"] or ""),
        "language_probability": payload["language_probability"],
    }


async def speak_explanation(
    db: Database, sarvam: SarvamClient, reader_id: UUID, event_id: UUID
) -> AsyncIterator[bytes]:
    """Speak a saved explanation. Free text is not accepted, so this is not an open TTS proxy."""
    async with db.reader_tx(reader_id) as conn:
        event = await (
            await conn.execute(
                "select payload from reader_events where event_id = %s and reader_id = %s"
                " and event_type = 'EXPLANATION_GENERATED'",
                (event_id, reader_id),
            )
        ).fetchone()
        if event is None:
            raise not_found("This explanation")
        await enforce_limits(conn, reader_id, sarvam)
        text = event["payload"]["answer"]
        for memory in await notes_of(conn, reader_id, event_id, event["payload"]):
            if memory["note"] and len(text) + len(memory["note"]) < MAX_ANSWER_CHARS:
                text = f"{text} {memory['note']}"
    language, log = event["payload"]["answer_language"], CallLog()
    parts = sarvam.speak(text, language, log)
    first: bytes | None
    try:
        first = await anext(parts)
    except SarvamError as error:
        first = None
        # A service that does not reply, or that refuses, does the same again. The reader waits.
        if error.code != "timeout" and not error.code.startswith("http_4"):
            with contextlib.suppress(SarvamError):
                first = await sarvam.synthesize(text, language, log)
    async with db.reader_tx(reader_id) as conn:
        await log.save(conn, reader_id)
    if first is None:
        raise ApiError(503, "speech_unavailable", "Audio is not available now. Read the text.")
    return _joined(first, parts)


async def _joined(first: bytes, parts: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
    """`parts` is at its end already when `first` is the complete speech."""
    yield first
    async for part in parts:
        yield part
