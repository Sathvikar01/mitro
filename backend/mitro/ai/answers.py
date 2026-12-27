"""One grounded answer, start to finish. Plain code decides every step; one model writes."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Coroutine
from dataclasses import dataclass, field, replace
from typing import Any, Literal
from uuid import UUID

from mitro import events
from mitro.ai import retrieval
from mitro.ai.prompts import (
    ANSWER_PROMPT,
    MEMORY_ANSWER_PROMPT,
    OWN_WORDS_PROMPT,
    QUERY_PROMPT,
    answer_system_prompt,
)
from mitro.ai.retrieval import Passage, SearchQuery
from mitro.ai.routing import choose_route
from mitro.ai.sarvam import CallLog, SarvamClient, SarvamError
from mitro.ai.validation import (
    FROM_MEMORY_ANSWER,
    NOTHING_KEPT_ANSWER,
    CheckedAnswer,
    InvalidAnswer,
    check_answer,
    latin_names,
    names_only_in,
    repeats_memory,
)
from mitro.db import Connection, Database
from mitro.errors import ApiError, not_found
from mitro.memory import intent, own_words, recall, writer
from mitro.memory.intent import Judged
from mitro.memory.pick import by_refs, check, inert, note_blocks
from mitro.memory.recall import Recalled, asks_for_example
from mitro.reading.books import get_book
from mitro.reading.text import utf16_slice

MAX_GENERATIONS = 2  # One answer, and at most one correction.
MAX_OUTPUT_TOKENS = 1100
CHECK_SECONDS = 3.0  # The check of the chosen notes takes about 0.5 s.
OWN_WORDS_SECONDS = 20.0  # Here the saved words are the answer.
MAX_OWN_WORDS = 3  # For a question about the reader's own words. Every other answer shows one note.

UNAVAILABLE = "The answer service did not respond. Your question is saved. Try again."
BOOK_PART = (
    "Answer only the part about the book. The app shows the reader's earlier words next to it."
)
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


@dataclass(frozen=True, slots=True)
class Produced:
    checked: CheckedAnswer
    passages: list[Passage] = field(default_factory=list)
    attempts: int = 0
    prompt: str = ANSWER_PROMPT
    wishes: list[Recalled] = field(default_factory=list)  # Those that shaped the answer.
    picked: list[Recalled] = field(default_factory=list)  # Shown next to the answer.
    own: list[UUID] = field(default_factory=list)  # Events with the words that were asked for.

    def notes(self) -> dict[UUID, str | None]:
        """The memories behind the answer. A wish shapes it and is not repeated."""
        if self.checked.status == "declined_spoiler":
            return {}
        return {m.id: None if m.wish else m.said for m in [*self.wishes, *self.picked]}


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
            notes = await own_words.notes_of(
                conn, reader_id, earlier["event_id"], earlier["payload"]
            )
            return _response(event, earlier, notes, log)
        await enforce_limits(conn, reader_id, sarvam)

    try:
        route = choose_route(
            question.text,
            has_selection=bool(selected),
            finished=finished,
            preset=question.preset,
        )
        produced = await _produce(
            db, sarvam, log, reader_id, book_id, event["event_id"], question, route, selected,
            limit, finished,
        )  # fmt: skip
    finally:
        # Cost and errors are saved also when no answer comes back.
        if log.rows:
            async with db.reader_tx(reader_id) as conn:
                saved = CallLog(log.request_id, list(log.rows))
                await saved.save(conn, reader_id)

    checked, notes = produced.checked, produced.notes()
    async with (db.writer_tx if notes else db.reader_tx)(reader_id) as conn:
        by_ref = {f"P{i}": p for i, p in enumerate(produced.passages, start=1)}
        citations = [
            events.Citation(
                passage_id=by_ref[c.ref].id,
                seq=by_ref[c.ref].seq,
                chapter_title=by_ref[c.ref].chapter_title,
                quote=c.quote,
            )
            for c in checked.citations
        ]
        explanation, created = await events.record(
            conn,
            reader_id,
            events.ExplanationGenerated(
                question_event_id=event["event_id"],
                status=checked.status,
                kind="translation" if route == "translate_selection" else "explanation",
                answer=checked.answer,
                answer_language=question.answer_language,
                citations=citations,
                model=sarvam.settings.chat_model if produced.attempts else None,
                prompt_version=produced.prompt,
                attempts=produced.attempts,
                own_event_ids=produced.own,
            ),
            f"explanation:{event['event_id']}",
            book_id=book_id,
            passage_id=citations[0].passage_id if citations else event["passage_id"],
            session_id=question.session_id,
            keep_first=True,
        )
        if notes and created:
            await writer.save_notes(conn, reader_id, explanation["event_id"], notes)
        saved_notes = await own_words.notes_of(
            conn, reader_id, explanation["event_id"], explanation["payload"]
        )
    return _response(event, explanation, saved_notes, log)


SHOW_ENGLISH = False


async def _produce(
    db: Database,
    sarvam: SarvamClient,
    log: CallLog,
    reader_id: UUID,
    book_id: UUID,
    question_id: UUID,
    question: Question,
    route: str,
    selected: list[tuple[Passage, str]],
    limit: int,
    finished: bool,
) -> Produced:
    language = question.answer_language
    if route == "spoiler_request":
        return Produced(CheckedAnswer("declined_spoiler", SPOILER_ANSWER[language]))

    words = "\n".join(text for _, text in selected)[:400]
    use_memory = sarvam.settings.memory_enabled and route != "translate_selection"
    # Only the words of the question count. In the selected words, "I said" belongs to a character.
    can_ask = use_memory and question.preset is None
    signs = can_ask and intent.can_be_about_reader(question.text)

    async def prepare(text: str, about: str = "") -> SearchQuery:
        names: list[str] = []
        if text and not retrieval.is_english(text):
            async with db.reader_tx(reader_id) as conn:
                names = await retrieval.names_in(conn, book_id, limit)
        query = await retrieval.prepare_query(text, sarvam, log, names, about)
        line = query.english.partition("\n")[0]
        if finished or not text or line == text:
            return query
        # The model can know the book, and the answer call can see this line.
        openers = re.findall(r"(?:^|[.!?] )([A-Z][a-z]+)", line)
        async with db.reader_tx(reader_id) as conn:
            leaked = await retrieval.leaked_names(
                conn, book_id, limit, latin_names(line), text, openers
            )
        if leaked:
            return SearchQuery(f"{text}\n{about}".strip(), query.vector, query.vector)
        return query

    alone: SearchQuery | None = None  # The question without the selected words.
    if signs or not selected:
        alone = await prepare(question.text)
        signs = signs or (can_ask and intent.can_be_about_reader(alone.english))

    async def look_back() -> Judged:
        """Whether the question asks for the reader's own words, and which saved words fit."""
        query = alone or await prepare(question.text)
        async with db.reader_tx(reader_id) as conn:
            saved = await own_words.saved(
                conn, reader_id, book_id, query, question_id, question.text
            )
        places = {p.id for p, _ in selected}
        saved = await own_words.closest(sarvam, log, saved, query, places)
        judging = intent.judge(sarvam, log, _with_english(question.text, query), words, saved)
        judged = await _within(judging, OWN_WORDS_SECONDS)
        if judged is None:
            # "I thought she slept, right?" is only about the book, also without the call.
            if intent.asks_for([question.text, query.english], question.text) == "book":
                return Judged("book")
            # "Nothing is kept" would be false here.
            raise ApiError(503, "answer_unavailable", UNAVAILABLE)
        return replace(judged, chosen=judged.chosen[-MAX_OWN_WORDS:])

    def only_own(judged: Judged, attempts: int = 0) -> Produced:
        own = [row["event_id"] for row in judged.chosen]
        checked = (
            CheckedAnswer("from_memory", FROM_MEMORY_ANSWER[language])
            if own
            else CheckedAnswer("not_in_text", NOTHING_KEPT_ANSWER[language])
        )
        return Produced(checked, attempts=attempts, prompt=OWN_WORDS_PROMPT, own=own)

    looked = await look_back() if signs else None
    if looked and looked.asks == "mine":
        return only_own(looked)

    query = alone
    if selected:
        seqs = [p.seq for p, _ in selected]
        first, last = min(seqs), max(seqs)
        around = [*seqs, first - 1, first - 2, first - 3, last + 1]
        async with db.reader_tx(reader_id) as conn:
            passages = await retrieval.load(
                conn, book_id, around, limit_seq=limit, always=frozenset(seqs)
            )
            use_memory = use_memory and await recall.has_any(conn, reader_id, book_id)
        if use_memory:
            # A ready-made button has no words of the reader, so the selected words are the topic.
            query = await prepare("" if question.preset else question.text, words)
            own_line, both_lines, _ = query.english.partition("\n")
            if looked is None and can_ask and both_lines and intent.can_be_about_reader(own_line):
                looked = await look_back()  # Only the translation shows it.
                if looked.asks == "mine":
                    return only_own(looked)
    else:
        assert query is not None
        async with db.reader_tx(reader_id) as conn:
            passages = await retrieval.search(conn, book_id, limit, query)
            use_memory = use_memory and await recall.has_any(conn, reader_id, book_id)
    found: list[Recalled] = []
    if use_memory and query:
        near = retrieval.for_notes(query)
        async with db.reader_tx(reader_id) as conn:
            found = await _recall(conn, reader_id, book_id, limit, near, language)
    wishes = [m for m in found if m.wish]
    candidates = [m for m in found if m.said and not m.wish]
    asked = question.text
    if (candidates or SHOW_ENGLISH) and query:
        asked = _with_english(asked, query)
    if looked and looked.asks == "both":
        # The saved words are chosen already. The answer call sees them, for "was I right?".
        # Words about a page after the reader's place stay out of that call.
        candidates = [_as_note(r) for r in looked.chosen if (r["seq"] or 0) <= limit]
        asked += f"\n({BOOK_PART})"

    async def write(
        sources: list[Passage], wishes: list[Recalled], notes: list[Recalled], budget: int
    ) -> tuple[CheckedAnswer | None, int]:
        return await _generate(
            db, sarvam, log, reader_id, book_id, question, route, selected, sources, wishes, notes,
            asked, limit, finished, budget=budget,
        )  # fmt: skip

    shown = [*wishes, *candidates]
    checked, attempts = await write(passages, wishes, candidates, MAX_GENERATIONS)
    if checked and checked.status == "not_in_text" and selected and route == "explain_selection":
        # The selection was not enough. Search the rest of what the reader has read, once.
        wider_query = alone or await prepare(question.text)
        async with db.reader_tx(reader_id) as conn:
            wider = await retrieval.search(conn, book_id, limit, wider_query)
        merged = sorted({p.seq: p for p in [*wider, *passages]}.values(), key=lambda p: p.seq)
        again, more = await write(merged, wishes, candidates, 1)
        attempts += more
        if again and again.status != "not_in_text":
            checked, passages = again, merged
    if (
        looked is None
        and can_ask
        and (
            (checked and checked.status == "from_memory") or (checked is None and _only_claims(log))
        )
    ):
        # The rules saw no sign, but the answer call did. Its word alone is not enough.
        looked = await look_back()
        if looked.asks == "mine":
            return only_own(looked, attempts)
    if checked and checked.status == "from_memory":
        checked = None  # The question has a part about the book, and this reply left it out.
    if checked is None and shown:
        # A memory must never cost the reader an answer about the book.
        checked, more = await write(passages, [], [], 1)
        attempts, wishes, shown = attempts + more, [], []
    both = looked is not None and looked.asks == "both"
    own = [row["event_id"] for row in looked.chosen] if looked and both else []
    if checked is None and (own or _only_claims(log)):
        checked = CheckedAnswer("not_in_text", NOTHING_KEPT_ANSWER[language])
    if checked is None:
        raise ApiError(
            502,
            "answer_unverified",
            "The answer did not match the book, so it is not shown. Try again or ask differently.",
        )
    picked: list[Recalled] = []
    if checked.status == "declined_spoiler":
        own = []
    elif own and checked.status == "not_in_text":
        checked = CheckedAnswer("from_memory", FROM_MEMORY_ANSWER[language])
    elif both and not own and checked.status == "answered":
        checked = replace(checked, answer=f"{checked.answer}\n\n{NOTHING_KEPT_ANSWER[language]}")
    elif not both and shown and (fitting := by_refs(checked.fitting or [], candidates)):
        one = check(sarvam, log, asked, words, checked, fitting[:1])
        picked = await _within(one, CHECK_SECONDS) or []
    prompt = MEMORY_ANSWER_PROMPT if shown else ANSWER_PROMPT
    return Produced(checked, passages, attempts, prompt, wishes, picked, own)


def _with_english(asked: str, query: SearchQuery) -> str:
    """The question in English helps the model to compare it with English notes."""
    line = query.english.partition("\n")[0].strip()
    if not line or line == asked.strip() or retrieval.is_english(asked):
        return asked
    return f"{asked}\n(in English, written by a machine: {line})"


def _as_note(row: dict[str, Any]) -> Recalled:
    """`seq` is the first selected passage. More of them can reach further, so they stay out."""
    words, about = row["words"], row["about"]
    if about and "\n" in about:
        about = None
    return Recalled(row["event_id"], "episodic", words, said=words, words=words, about=about)


async def _within[T](checking: Coroutine[Any, Any, T | None], seconds: float) -> T | None:
    """What the check says, or None. A slow or broken check never costs the reader an answer."""
    try:
        async with asyncio.timeout(seconds):
            return await checking
    except (SarvamError, TimeoutError):
        return None


def _only_claims(log: CallLog) -> bool:
    """Whether each reply told the reader what they did before. The question asked for that."""
    codes = [
        row.get("error_code")
        for row in log.rows
        if row["service"] == "chat" and row["prompt_version"] != QUERY_PROMPT
    ]
    return bool(codes) and set(codes) == {"claim_about_reader"}


async def _recall(
    conn: Connection,
    reader_id: UUID,
    book_id: UUID,
    limit: int,
    query: SearchQuery,
    language: str,
) -> list[Recalled]:
    """The memories that fit, each with what the reader said. Without that, nothing can be shown."""
    found = await recall.recall(conn, reader_id, book_id, limit, query)
    own = await own_words.load(conn, reader_id, [m.id for m in found])
    result = []
    for memory in found:
        if row := own.get(memory.id):
            said = own_words.say(row["words"], row["event_type"], language, row["about"])
            result.append(replace(memory, said=said, words=row["words"], about=row["about"]))
        elif memory.wish:
            result.append(memory)
    return result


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
    wishes: list[Recalled],
    notes: list[Recalled],
    asked: str,
    limit: int,
    finished: bool,
    *,
    budget: int,
) -> tuple[CheckedAnswer | None, int]:
    sources = {f"P{i}": p.content for i, p in enumerate(passages, start=1)}
    own = [text for m in notes for text in (m.text, m.words, m.about) if text]
    example = any(asks_for_example(m.text) for m in wishes)
    memories = bool(wishes or notes)
    language = question.answer_language
    prompt = MEMORY_ANSWER_PROMPT if memories else ANSWER_PROMPT
    proof = route == "ask_book" and not memories
    messages = [
        {"role": "system", "content": answer_system_prompt(route, language, prompt, example)},
        {
            "role": "user",
            "content": _user_message(
                asked, selected, passages, wishes, notes, None if finished else limit, proof
            ),
        },
    ]
    for attempt in range(1, budget + 1):
        try:
            raw = await sarvam.chat(
                messages, log, prompt_version=prompt, max_tokens=MAX_OUTPUT_TOKENS
            )
            row = log.rows[-1]  # The choice of the notes adds its own row at any time.
        except SarvamError as error:
            raise ApiError(
                503,
                "answer_unavailable",
                UNAVAILABLE,
            ) from error
        try:
            checked = check_answer(raw, sources, language, memories, bool(notes), proof)
            if checked.status == "declined_spoiler":
                return CheckedAnswer("declined_spoiler", SPOILER_ANSWER[language]), attempt
            if checked.status == "from_memory":  # Its text is fixed, so there is nothing to check.
                return checked, attempt
            if repeats_memory(checked.answer, own, " ".join([question.text, *sources.values()])):
                raise InvalidAnswer(
                    "ANSWER repeats the words of a note. Write there only what the passages say, "
                    "and take an example from somewhere else."
                )
            names = [*checked.names, *(latin_names(checked.answer) if language == "en" else [])]
            # Not `asked`: its English line is written by a model, and that model can know the book.
            known = " ".join([question.text, *sources.values(), *(m.text for m in wishes)])
            if suspects := names_only_in(names, own, known):
                async with db.reader_tx(reader_id) as conn:
                    suspects = await retrieval.not_in_book(conn, book_id, limit, suspects)
            if suspects:
                raise InvalidAnswer(
                    "The answer used a name that only a note has. Use only what the passages say."
                )
            if not finished:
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
            row.update(status="invalid_output", error_code=_reason_code(str(problem)))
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
        ("PROOF", "no_proof"),
        ("layout marks", "layout_marks"),
        ("layout", "bad_layout"),
        ("longer", "too_long"),
        ("language", "wrong_language"),
        ("citation", "no_valid_citation"),
        ("about the reader", "claim_about_reader"),
        ("words of a note", "memory_in_answer"),
        ("name", "unread_name"),
    ):
        if marker in reason:
            return code
    return "invalid"


def _user_message(
    question: str,
    selected: list[tuple[Passage, str]],
    passages: list[Passage],
    wishes: list[Recalled],
    notes: list[Recalled],
    limit: int | None = None,
    proof: bool = False,
) -> str:
    """`limit` is the reader's place. It is None when the reader finished the book."""
    parts = [
        f'<passage ref="P{i}" chapter="{inert(p.chapter_title)}">\n{inert(p.content)}\n</passage>'
        for i, p in enumerate(passages, start=1)
    ]
    if limit and passages and passages[-1].seq == limit:
        parts.append("(The reader stopped here. The book goes on, and they do not know how.)")
    if selected:
        parts.append(f"<selected>\n{inert(chr(10).join(t for _, t in selected))}\n</selected>")
    parts += [f"<wish>\n{inert(m.text)}\n</wish>" for m in wishes]
    if notes:
        parts.append(note_blocks(notes))
    parts.append(f"<question>\n{inert(question)}\n</question>")
    if proof:
        parts.append(_PROOF)
    return "\n\n".join(parts)


# At the end, after the question: the model starts with its first idea, and then it keeps to it.
_PROOF = """Write this line first, in English:
PROOF: ref | 4 to 20 words copied from that passage | FULL, PLAN, PART or NONE
FULL: these words say exactly what is asked. For a meaning, they show the use.
PLAN: somebody only says, wants or expects it.
PART: they are about another moment, amount, person or cause.
NONE: no passage says it. Write "- | -" for the ref and the words.
Only FULL allows STATUS: answered."""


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
    started = await (await conn.execute("select app.count_paid_start() as n")).fetchone()
    if started and started["n"] > sarvam.settings.minute_call_limit:
        raise ApiError(429, "too_fast", "Too many questions in one minute. Wait a moment.")


def _response(
    question: dict[str, Any],
    explanation: dict[str, Any],
    memories: list[dict[str, Any]],
    log: CallLog,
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
        "memories": memories,
        "cost_inr": round(log.cost_inr, 5),
    }
