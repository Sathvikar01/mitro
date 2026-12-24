"""One grounded answer, start to finish. Plain code decides every step; one model writes."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from serene_reads import events
from serene_reads.ai import retrieval
from serene_reads.ai.prompts import ANSWER_PROMPT, answer_system_prompt
from serene_reads.ai.retrieval import Passage
from serene_reads.ai.routing import choose_route
from serene_reads.ai.sarvam import CallLog, SarvamClient, SarvamError
from serene_reads.ai.validation import CheckedAnswer, InvalidAnswer, check_answer, latin_names
from serene_reads.db import Connection, Database
from serene_reads.errors import ApiError, not_found
from serene_reads.reading.books import get_book
from serene_reads.reading.text import utf16_slice

MAX_GENERATIONS = 2  # One answer, and at most one correction.
MAX_OUTPUT_TOKENS = 1100

SPOILER_ANSWER = {
    "en": "That part is ahead of where you are, so I will not tell you. Read on to find out.",
    "kn": "ಅದು ನೀವು ಇನ್ನೂ ಓದದ ಭಾಗದಲ್ಲಿದೆ, ಆದ್ದರಿಂದ ನಾನು ಹೇಳುವುದಿಲ್ಲ. ಮುಂದೆ ಓದಿ ತಿಳಿದುಕೊಳ್ಳಿ.",
    "hi": "यह हिस्सा आपने अभी नहीं पढ़ा है, इसलिए मैं नहीं बताऊँगा। आगे पढ़कर जानिए।",
}


@dataclass(frozen=True, slots=True)
class Selection:
    passage_id: UUID
    start_offset: int
    end_offset: int


@dataclass(frozen=True, slots=True)
class Question:
    text: str
    answer_language: str
    input_mode: Literal["text", "voice"]
    selections: list[Selection]
    preset: Literal["explain", "translate"] | None
    transcript_event_id: UUID | None
    session_id: UUID | None
    key: str


async def answer_question(
    db: Database, sarvam: SarvamClient, reader_id: UUID, book_id: UUID, question: Question
) -> dict[str, Any]:
    log = CallLog()
    async with db.reader_tx(reader_id) as conn:
        book = await get_book(conn, reader_id, book_id)
        limit = max(1, book["furthest_seq"] or 1)
        finished = book["completed_at"] is not None
        selected = await _load_selection(conn, book_id, question.selections)
        quote = "\n".join(text for _, text in selected) or None
        await _record_correction(conn, reader_id, book_id, question)
        event, _ = await events.record(
            conn,
            reader_id,
            events.QuestionAsked(
                question=question.text,
                answer_language=question.answer_language,
                input_mode=question.input_mode,
                preset=question.preset,
                selection=quote,
                transcript_event_id=question.transcript_event_id,
                furthest_seq=limit,
            ),
            f"question:{question.key}",
            book_id=book_id,
            passage_id=selected[0][0].id if selected else None,
            session_id=question.session_id,
        )
        earlier = await events.find(conn, reader_id, f"explanation:{event['event_id']}")
        if earlier:
            return _response(event, earlier, log)
        await enforce_limits(conn, reader_id, sarvam)

    try:
        route = choose_route(
            question.text,
            has_selection=bool(selected),
            finished=finished,
            preset=question.preset,
        )
        checked, passages, attempts = await _produce(
            db, sarvam, log, reader_id, book_id, question, route, selected, limit, finished
        )
    finally:
        # Cost and errors are saved also when no answer comes back.
        if log.rows:
            async with db.reader_tx(reader_id) as conn:
                saved = CallLog(log.request_id, list(log.rows))
                await saved.save(conn, reader_id)

    async with db.reader_tx(reader_id) as conn:
        by_ref = {f"P{i}": p for i, p in enumerate(passages, start=1)}
        citations = [
            events.Citation(
                passage_id=by_ref[c.ref].id,
                seq=by_ref[c.ref].seq,
                chapter_title=by_ref[c.ref].chapter_title,
                quote=c.quote,
            )
            for c in checked.citations
        ]
        explanation, _ = await events.record(
            conn,
            reader_id,
            events.ExplanationGenerated(
                question_event_id=event["event_id"],
                status=checked.status,
                kind="translation" if route == "translate_selection" else "explanation",
                answer=checked.answer,
                answer_language=question.answer_language,
                citations=citations,
                model=sarvam.settings.chat_model if attempts else None,
                prompt_version=ANSWER_PROMPT,
                attempts=attempts,
            ),
            f"explanation:{event['event_id']}",
            book_id=book_id,
            passage_id=citations[0].passage_id if citations else event["passage_id"],
            session_id=question.session_id,
            keep_first=True,
        )
    return _response(event, explanation, log)


async def _produce(
    db: Database,
    sarvam: SarvamClient,
    log: CallLog,
    reader_id: UUID,
    book_id: UUID,
    question: Question,
    route: str,
    selected: list[tuple[Passage, str]],
    limit: int,
    finished: bool,
) -> tuple[CheckedAnswer, list[Passage], int]:
    declined = CheckedAnswer("declined_spoiler", SPOILER_ANSWER[question.answer_language])
    if route == "spoiler_request":
        return declined, [], 0

    if selected:
        seqs = [p.seq for p, _ in selected]
        first, last = min(seqs), max(seqs)
        around = [*seqs, first - 1, first - 2, first - 3, last + 1]
        async with db.reader_tx(reader_id) as conn:
            passages = await retrieval.load(
                conn, book_id, around, limit_seq=limit, always=frozenset(seqs)
            )
    else:
        passages = await _retrieve(db, sarvam, log, reader_id, book_id, question.text, limit)

    checked, attempts = await _generate(
        db, sarvam, log, reader_id, book_id, question, route, selected, passages, limit, finished
    )
    if checked and checked.status == "not_in_text" and selected and route == "explain_selection":
        # The selection was not enough. Search the rest of what the reader has read, once.
        wider = await _retrieve(db, sarvam, log, reader_id, book_id, question.text, limit)
        merged = sorted({p.seq: p for p in [*wider, *passages]}.values(), key=lambda p: p.seq)
        again, more = await _generate(
            db,
            sarvam,
            log,
            reader_id,
            book_id,
            question,
            route,
            selected,
            merged,
            limit,
            finished,
            budget=1,
        )
        attempts += more
        if again and again.status != "not_in_text":
            checked, passages = again, merged
    if checked is None:
        raise ApiError(
            502,
            "answer_unverified",
            "The answer did not match the book, so it is not shown. Try again or ask differently.",
        )
    return checked, passages, attempts


async def _retrieve(
    db: Database,
    sarvam: SarvamClient,
    log: CallLog,
    reader_id: UUID,
    book_id: UUID,
    question: str,
    limit: int,
) -> list[Passage]:
    query = await retrieval.prepare_query(question, retrieval.is_english(question), sarvam, log)
    async with db.reader_tx(reader_id) as conn:
        return await retrieval.search(conn, book_id, limit, query)


async def _generate(
    db: Database,
    sarvam: SarvamClient,
    log: CallLog,
    reader_id: UUID,
    book_id: UUID,
    question: Question,
    route: str,
    selected: list[tuple[Passage, str]],
    passages: list[Passage],
    limit: int,
    finished: bool,
    *,
    budget: int = MAX_GENERATIONS,
) -> tuple[CheckedAnswer | None, int]:
    sources = {f"P{i}": p.content for i, p in enumerate(passages, start=1)}
    language = question.answer_language
    messages = [
        {"role": "system", "content": answer_system_prompt(route, language)},
        {"role": "user", "content": _user_message(question.text, selected, passages)},
    ]
    for attempt in range(1, budget + 1):
        try:
            raw = await sarvam.chat(
                messages, log, prompt_version=ANSWER_PROMPT, max_tokens=MAX_OUTPUT_TOKENS
            )
        except SarvamError as error:
            raise ApiError(
                503,
                "answer_unavailable",
                "The answer service did not respond. Your question is saved. Try again.",
            ) from error
        try:
            checked = check_answer(raw, sources, language)
            if checked.status == "declined_spoiler":
                return CheckedAnswer("declined_spoiler", SPOILER_ANSWER[language]), attempt
            if not finished:
                names = [*checked.names, *(latin_names(checked.answer) if language == "en" else [])]
                known = " ".join([question.text, *sources.values()])
                async with db.reader_tx(reader_id) as conn:
                    leaked = await retrieval.leaked_names(conn, book_id, limit, names, known)
                if leaked:
                    # Do not repeat the names: the correction must not teach them to the model.
                    raise InvalidAnswer(
                        "The answer used a name that the passages do not contain. "
                        "Use only what the passages say."
                    )
            return checked, attempt
        except InvalidAnswer as problem:
            log.rows[-1].update(status="invalid_output", error_code=_reason_code(str(problem)))
            messages += [
                {"role": "assistant", "content": raw[:3000] or "(empty)"},
                {
                    "role": "user",
                    "content": f"{problem} Write the full reply again in the required layout.",
                },
            ]
    return None, budget


def _reason_code(reason: str) -> str:
    for marker, code in (
        ("layout marks", "layout_marks"),
        ("layout", "bad_layout"),
        ("longer", "too_long"),
        ("language", "wrong_language"),
        ("citation", "no_valid_citation"),
        ("name", "unread_name"),
    ):
        if marker in reason:
            return code
    return "invalid"


def _user_message(
    question: str, selected: list[tuple[Passage, str]], passages: list[Passage]
) -> str:
    parts = [
        f'<passage ref="P{i}" chapter="{_inert(p.chapter_title)}">\n{_inert(p.content)}\n</passage>'
        for i, p in enumerate(passages, start=1)
    ]
    if selected:
        parts.append(f"<selected>\n{_inert(chr(10).join(t for _, t in selected))}\n</selected>")
    parts.append(f"<question>\n{_inert(question)}\n</question>")
    return "\n\n".join(parts)


def _inert(text: str) -> str:
    """Stop book text and questions from closing or opening our own tags."""
    return re.sub(r"<(?=/?(?:passage|selected|question)\b)", "(", text, flags=re.IGNORECASE)


async def _record_correction(
    conn: Connection, reader_id: UUID, book_id: UUID, question: Question
) -> None:
    """Keep the first transcript and store the reader's correction next to it."""
    if question.transcript_event_id is None:
        return
    row = await (
        await conn.execute(
            "select payload ->> 'transcript' as transcript from reader_events"
            " where event_id = %s and reader_id = %s and event_type = 'VOICE_TRANSCRIBED'",
            (question.transcript_event_id, reader_id),
        )
    ).fetchone()
    if row is None:
        raise not_found("The transcript")
    if row["transcript"] != question.text:
        await events.record(
            conn,
            reader_id,
            events.TranscriptCorrected(
                transcript_event_id=question.transcript_event_id,
                original=row["transcript"],
                corrected=question.text,
            ),
            f"correction:{question.key}",
            book_id=book_id,
            session_id=question.session_id,
        )


async def _load_selection(
    conn: Connection, book_id: UUID, selections: list[Selection]
) -> list[tuple[Passage, str]]:
    result = []
    for selection in selections:
        row = await (
            await conn.execute(
                "select p.id, p.seq, p.content, p.kind, c.title as chapter_title from passages p"
                " join chapters c on c.id = p.chapter_id where p.id = %s and p.book_id = %s",
                (selection.passage_id, book_id),
            )
        ).fetchone()
        if row is None:
            raise not_found("The selected passage")
        quote = utf16_slice(row["content"], selection.start_offset, selection.end_offset)
        result.append((Passage(**row), quote))
    return sorted(result, key=lambda item: item[0].seq)


async def enforce_limits(conn: Connection, reader_id: UUID, sarvam: SarvamClient) -> None:
    row = await (
        await conn.execute(
            "select count(*) filter (where created_at > now() - interval '1 minute') as minute,"
            " count(*) as day, app.spend_today_inr() as spend from model_calls"
            " where reader_id = %s and created_at > now() - interval '1 day'",
            (reader_id,),
        )
    ).fetchone()
    if row and row["minute"] >= sarvam.settings.minute_call_limit:
        raise ApiError(429, "too_fast", "Too many questions in one minute. Wait a moment.")
    if row and row["spend"] >= sarvam.settings.daily_spend_limit_inr:
        raise ApiError(429, "daily_limit", "Answers and audio are used up for today. Keep reading.")
    if row and row["day"] >= sarvam.settings.daily_call_limit:
        raise ApiError(429, "daily_limit", "You reached today's limit for answers and audio.")


def _response(
    question: dict[str, Any], explanation: dict[str, Any], log: CallLog
) -> dict[str, Any]:
    return {
        "question_event_id": question["event_id"],
        "explanation_event_id": explanation["event_id"],
        "request_id": log.request_id,
        **{
            key: explanation["payload"][key]
            for key in ("status", "kind", "answer", "answer_language", "citations", "attempts")
        },
        "selection": question["payload"]["selection"],
        "cost_inr": round(log.cost_inr, 5),
    }
