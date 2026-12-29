"""One grounded answer, start to finish. Plain code decides every step; one model writes."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Coroutine
from dataclasses import dataclass, field, replace
from typing import Any, Literal
from uuid import UUID

from mitro import events
from mitro.ai import claims, retrieval
from mitro.ai.limits import enforce_limits
from mitro.ai.prompts import (
    ANSWER_PROMPT,
    MEMORY_ANSWER_PROMPT,
    OWN_WORDS_PROMPT,
    answer_system_prompt,
)
from mitro.ai.retrieval import Asked, Passage, SearchQuery
from mitro.ai.routing import choose_route
from mitro.ai.sarvam import (
    HOLD_ANSWER,
    TRANSLATE_PER_CHARACTER,
    CallLog,
    SarvamClient,
    SarvamError,
)
from mitro.ai.validation import (
    FROM_MEMORY_ANSWER,
    NOT_IN_TEXT_ANSWER,
    NOTHING_KEPT_ANSWER,
    NOTHING_READ_ANSWER,
    WHICH_DAY_ANSWER,
    CheckedAnswer,
    InvalidAnswer,
    check_answer,
    latin_names,
    names_only_in,
    repeats_memory,
    saved_answer,
)
from mitro.companion import settings as companion
from mitro.db import Connection, Database
from mitro.errors import ApiError, not_found
from mitro.languages import texts
from mitro.memory import insights, intent, own_words, recall, when, writer
from mitro.memory.intent import Judged
from mitro.memory.pick import by_refs, check, inert, note_blocks
from mitro.memory.recall import Recalled, asks_for_example
from mitro.reading.books import get_book
from mitro.reading.text import utf16_slice

logger = logging.getLogger(__name__)

# The web page waits 90 s, and the hold of the money ends after 180 s.
MAX_REQUEST_SECONDS = 75.0
MAX_GENERATIONS = 2  # One answer, and at most one correction.
MAX_OUTPUT_TOKENS = 1100
CHECK_SECONDS = 3.0  # The check of the chosen notes takes about 0.5 s.
OWN_WORDS_SECONDS = 20.0  # Here the saved words are the answer.
MAX_OWN_WORDS = 3  # For a question about the reader's own words. Every other answer shows one note.

UNAVAILABLE = "The answer service did not respond. Your question is saved. Try again."
BOOK_PART = (
    "Answer only the part about the book. The app shows the reader's earlier words next to it."
)
IN_ORDER = "When two wishes do not fit together, follow the one that stands first."
SPOILER_ANSWER = texts("spoiler")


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
    up_to_seq: int | None = None  # The reader chose "only up to here".


@dataclass(slots=True)
class Trace:
    """What the request did, for the event of the answer and for the log. No words of the reader."""

    route: str
    asks: intent.Asks | None = None
    steps: list[str] = field(default_factory=list)
    seen: set[int] = field(default_factory=set)

    def of(self, log: CallLog) -> events.AnswerTrace:
        return events.AnswerTrace(
            request_id=log.request_id,
            route=self.route,
            asks=self.asks,
            steps=self.steps,
            seen=sorted(self.seen),
        )

    def write(self, log: CallLog, outcome: str, started: float) -> None:
        ready = ("answered", "from_memory", "not_in_text", "declined_spoiler")
        logger.log(
            logging.INFO if outcome in ready else logging.WARNING,
            "answer %s: %s route=%s asks=%s steps=%s calls=%d errors=%s cost=%.4f seconds=%.1f",
            log.request_id, outcome, self.route, self.asks, ",".join(self.steps), len(log.rows),
            ",".join(row["error_code"] for row in log.rows if row.get("error_code")) or "none",
            log.cost_inr, time.monotonic() - started,
        )  # fmt: skip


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
        kept = [m for m in self.wishes if m.scope != "session"]  # A session has no memories.
        return {m.id: None if m.wish else m.said for m in [*kept, *self.picked]}


async def answer_question(
    db: Database, sarvam: SarvamClient, reader_id: UUID, book_id: UUID, question: Question
) -> dict[str, Any]:
    started = time.monotonic()
    log = CallLog(ends_at=started + MAX_REQUEST_SECONDS)
    async with db.reader_tx(reader_id) as conn:
        book = await get_book(conn, reader_id, book_id)
        furthest = book["furthest_seq"] or 0  # 0: the reader has not opened the book.
        limit = min(furthest, question.up_to_seq or furthest)
        # A new try keeps the place of the first one, also when the reader has read on since then.
        before = await events.find(conn, reader_id, f"question:{question.key}")
        place = before["payload"].get("furthest_seq") if before else None
        if place:
            limit = min(limit, place)
        # With an earlier limit, the rest of a finished book is a spoiler again.
        finished = book["completed_at"] is not None and limit >= furthest
        only_here = question.up_to_seq is not None and limit < furthest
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
                furthest_seq=place or max(1, limit),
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
        route = choose_route(
            question.text,
            has_selection=bool(selected),
            finished=finished,
            preset=question.preset,
        )
        if route != "spoiler_request":  # That answer is ready and free, also at the daily limit.
            hold = _most(question, _topic(selected))
            await enforce_limits(conn, reader_id, sarvam, log, hold)

    trace = Trace(route)
    outcome = "failed"
    try:
        produced = await _produce(
            db, sarvam, log, trace, reader_id, book_id, event, question, selected,
            limit, finished, only_here, not event["without_memory"],
        )  # fmt: skip
        outcome = produced.checked.status
    except ApiError as error:
        outcome = error.code
        raise
    except SarvamError as error:
        outcome = f"{error.service}_{error.code}"
        raise ApiError(503, "answer_unavailable", UNAVAILABLE) from error
    finally:
        trace.write(log, outcome, started)
        # Cost and errors are saved also when no answer comes back.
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
                trace=trace.of(log),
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


async def _produce(
    db: Database,
    sarvam: SarvamClient,
    log: CallLog,
    trace: Trace,
    reader_id: UUID,
    book_id: UUID,
    event: dict[str, Any],
    question: Question,
    selected: list[tuple[Passage, str]],
    limit: int,
    finished: bool,
    only_here: bool,
    with_memory: bool,
) -> Produced:
    language, route = question.answer_language, trace.route
    if route == "spoiler_request":
        return Produced(CheckedAnswer("declined_spoiler", SPOILER_ANSWER[language]))

    words = _topic(selected)
    use_memory = sarvam.settings.memory_enabled and with_memory and route != "translate_selection"
    # Only the words of the question count. In the selected words, "I said" belongs to a character.
    can_ask = use_memory and question.preset is None
    signs_of_past = question.preset is None and route != "translate_selection"
    signs_of_past = signs_of_past and intent.can_be_about_reader(question.text)
    signs = can_ask and signs_of_past
    ready = Asked(sarvam, log, question.text, words)
    if not selected:
        signs = signs or (can_ask and intent.can_be_about_reader((await ready.alone()).english))

    async def look_back() -> Judged:
        """Whether the question asks for the reader's own words, and which saved words fit."""
        trace.steps.append("look_back")
        query = await ready.alone()
        async with db.reader_tx(reader_id) as conn:
            zone = companion.zone((await companion.get_settings(conn, reader_id))["timezone"])
            today = event["created_at"].astimezone(zone).date()
            # The reader's own time words come before those of the translation.
            text, english = when.named(question.text, today), when.named(query.english, today)
            named = text.what or english.what
            place = own_words.EVERYWHERE
            if named == "ambiguous":
                if intent.asks_for([query.english], question.text) == "mine":
                    trace.asks = "mine"
                    return Judged("mine", unclear=True)
            elif named == "session":
                place = await when.last_session(conn, reader_id, book_id, question.session_id, zone)
            elif named:
                place = when.between(named, zone)
            about = f"{text.rest} {english.rest}"
            place = replace(place, first=when.asks_first(about))
            saved = await own_words.saved(
                conn, reader_id, book_id, query, event["event_id"], text.rest,
                limit if only_here else None, place,
                source_index=sarvam.settings.memory_source_index_enabled,
            )  # fmt: skip
            newer = await insights.newer(conn, reader_id, book_id, limit, only_here)
        kept = saved
        places = {p.id for p, _ in selected}
        first = about if place.first else ""
        saved = await own_words.closest(sarvam, log, saved, query, places, first, asked=text.rest)
        asked = _with_english(text.rest, english.rest)
        judging = intent.judge(sarvam, log, asked, words, saved, place.first)
        judged = await _within(judging, OWN_WORDS_SECONDS)
        if judged is None:
            # "I thought she slept, right?" is only about the book, also without the call.
            if intent.asks_for([question.text, query.english], question.text) == "book":
                trace.asks = "book"
                return Judged("book")
            # "Nothing is kept" would be false here.
            raise ApiError(503, "answer_unavailable", UNAVAILABLE)
        trace.asks = judged.asks
        time_words = f"{question.text} {query.english}"
        judged = replace(judged, chosen=own_words.of_time(time_words, judged.chosen, kept, newer))
        return replace(judged, chosen=judged.limited(asked, MAX_OWN_WORDS), days=place.label)

    def nothing(judged: Judged) -> str:
        """The days stand there, so the reader sees that no other day took their place."""
        days = f" ({judged.days})" if judged.days else ""
        return NOTHING_KEPT_ANSWER[language] + days

    def only_own(judged: Judged, attempts: int = 0) -> Produced:
        own = [row["event_id"] for row in judged.chosen]
        if judged.unclear:
            checked = CheckedAnswer("not_in_text", WHICH_DAY_ANSWER[language])
        elif own:
            checked = CheckedAnswer("from_memory", FROM_MEMORY_ANSWER[language])
        else:
            checked = CheckedAnswer("not_in_text", nothing(judged))
        return Produced(checked, attempts=attempts, prompt=OWN_WORDS_PROMPT, own=own)

    looked = await look_back() if signs else None
    if looked and looked.asks == "mine":
        return only_own(looked)

    query: SearchQuery | None = None
    if selected:
        picked_words: dict[int, str] = {}
        for p, text in selected:
            picked_words[p.seq] = "\n".join(filter(None, [picked_words.get(p.seq), text]))
        seqs = list(picked_words)
        first, last = min(seqs), max(seqs)
        around = [*seqs, first - 1, first - 2, first - 3, last + 1]
        async with db.reader_tx(reader_id) as conn:
            passages = await retrieval.load(
                conn, book_id, around, limit_seq=limit, selected=picked_words
            )
            use_memory = use_memory and await recall.has_any(
                conn, reader_id, book_id, question.session_id
            )
        if use_memory:
            # A ready-made button has no words of the reader, so the selected words are the topic.
            query = await (ready.only_selected() if question.preset else ready.with_selected())
            if looked is None and can_ask:
                in_english = await ready.english(question.text)
                if intent.can_be_about_reader(in_english):  # Only the translation shows it.
                    looked = await look_back()
                    if looked.asks == "mine":
                        return only_own(looked)
    else:
        query = await ready.alone()
        async with db.reader_tx(reader_id) as conn:
            passages = await retrieval.search(conn, book_id, limit, query)
            use_memory = use_memory and await recall.has_any(
                conn, reader_id, book_id, question.session_id
            )
    found: list[Recalled] = []
    if use_memory and query:
        near = retrieval.for_notes(query)
        async with db.reader_tx(reader_id) as conn:
            found = await _recall(
                conn, reader_id, book_id, limit, near, language, only_here, question.session_id
            )
    wishes = [m for m in found if m.wish]
    candidates = [m for m in found if m.said and not m.wish]
    asked = question.text
    if candidates and not question.preset:
        asked = _with_english(asked, await ready.english(question.text))
    if looked and looked.asks == "both":
        # The saved words are chosen already. The answer call sees them, for "was I right?".
        # Words about a page after the reader's place stay out of that call.
        candidates = [_as_note(r) for r in looked.chosen if (r["seq"] or 0) <= limit]
        asked += f"\n({BOOK_PART})"

    async def write(
        step: str,
        sources: list[Passage],
        wishes: list[Recalled],
        notes: list[Recalled],
        budget: int,
    ) -> tuple[CheckedAnswer | None, int]:
        calls = len(log.rows)
        try:
            return await _generate(
                db, sarvam, log, reader_id, book_id, question, route, selected, sources, wishes,
                notes, asked, limit, finished, budget=budget,
            )  # fmt: skip
        finally:
            if len(log.rows) > calls:  # Without time for a call, the model saw nothing.
                trace.steps.append(step)
                trace.seen.update(p.seq for p in sources)

    shown = [*wishes, *candidates]
    checked: CheckedAnswer | None = CheckedAnswer("not_in_text", NOTHING_READ_ANSWER[language])
    attempts = 0
    if passages:  # Without them, no reply of the model could pass the checks.
        checked, attempts = await write("answer", passages, wishes, candidates, MAX_GENERATIONS)
    else:  # The ready sentence uses no memory, so none is shown.
        wishes, shown = [], []
    if checked and checked.status == "not_in_text" and selected and route == "explain_selection":
        # The selection was not enough. Search the rest of what the reader has read, once.
        wider_query = await ready.alone()
        async with db.reader_tx(reader_id) as conn:
            wider = await retrieval.search(conn, book_id, limit, wider_query)
        merged = sorted({p.seq: p for p in [*wider, *passages]}.values(), key=lambda p: p.seq)
        try:
            again, more = await write("wider", merged, wishes, candidates, 1)
        except SarvamError:  # The first answer passed its checks and stays.
            again, more = None, int("wider" in trace.steps)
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
        checked, more = await write("without_notes", passages, [], [], 1)
        attempts, wishes, shown = attempts + more, [], []
    both = looked is not None and looked.asks == "both"
    own = [row["event_id"] for row in looked.chosen] if looked and both else []
    # Only a question about the past can be answered with "nothing is kept". A button is not one.
    past = both or (looked is None and signs_of_past)
    if checked is None and (own or (past and _only_claims(log))):
        checked = CheckedAnswer("not_in_text", NOTHING_KEPT_ANSWER[language])
    if checked is None and _is_last(log, "unproven_claim"):
        # Nothing of it stands in what the reader has read. That is an answer too.
        checked = CheckedAnswer("not_in_text", NOT_IN_TEXT_ANSWER[language])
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
    elif looked and both and not own and checked.status == "answered":
        checked = replace(checked, answer=f"{checked.answer}\n\n{nothing(looked)}")
    elif not both and shown and (fitting := by_refs(checked.fitting or [], candidates)):
        trace.steps.append("note_check")
        one = check(sarvam, log, asked, words, checked, fitting[:1])
        picked = await _within(one, CHECK_SECONDS) or []
    prompt = MEMORY_ANSWER_PROMPT if shown else ANSWER_PROMPT
    return Produced(checked, passages, attempts, prompt, wishes, picked, own)


def _with_english(asked: str, english: str) -> str:
    """A translation helps the model with the notes, but it often breaks a name."""
    line = " ".join(english.split())
    if not line or english == asked or retrieval.is_english(asked):
        return asked
    return f"{asked}\n(machine translation, names can be wrong: {line})"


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


def _is_last(log: CallLog, code: str) -> bool:
    prompts = (ANSWER_PROMPT, MEMORY_ANSWER_PROMPT)
    codes = [row.get("error_code") for row in log.rows if row.get("prompt_version") in prompts]
    return bool(codes) and codes[-1] == code


def _only_claims(log: CallLog) -> bool:
    """Whether each reply told the reader what they did before. The question asked for that."""
    prompts = (ANSWER_PROMPT, MEMORY_ANSWER_PROMPT)  # The router and the checks say nothing here.
    codes = [row.get("error_code") for row in log.rows if row.get("prompt_version") in prompts]
    return bool(codes) and set(codes) == {"claim_about_reader"}


async def _recall(
    conn: Connection,
    reader_id: UUID,
    book_id: UUID,
    limit: int,
    query: SearchQuery,
    language: str,
    only_here: bool,
    session_id: UUID | None,
) -> list[Recalled]:
    """The memories that fit, each with what the reader said. Without that, nothing can be shown."""
    found = await recall.recall(conn, reader_id, book_id, limit, query, only_here, session_id)
    own = await own_words.load(conn, reader_id, [m.id for m in found])
    result = []
    for memory in found:
        if row := own.get(memory.id):
            said = own_words.say(row["words"], row["event_type"], language, row["about"])
            result.append(replace(memory, said=said, words=row["words"], about=row["about"]))
        elif memory.wish:
            result.append(memory)
    return result


def _topic(selected: list[tuple[Passage, str]]) -> str:
    return "\n".join(text for _, text in selected)[:400]


def _most(question: Question, words: str) -> float:
    """What the answer may cost. To translate a long question costs more than to answer it."""
    parts = [question.text, words]
    translated = sum(len(part) for part in parts if not retrieval.is_english(part))
    return HOLD_ANSWER + translated * TRANSLATE_PER_CHARACTER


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
    # The narrowest wish about examples decides, and it can also be "no examples".
    example = next((a for m in wishes if (a := asks_for_example(m.text)) is not None), False)
    memories = bool(wishes or notes)
    language = question.answer_language
    prompt = MEMORY_ANSWER_PROMPT if memories else ANSWER_PROMPT
    messages = [
        {"role": "system", "content": answer_system_prompt(route, language, prompt, example)},
        {"role": "user", "content": _user_message(asked, selected, passages, wishes, notes)},
    ]
    for attempt in range(1, budget + 1):
        raw = await sarvam.chat(messages, log, prompt_version=prompt, max_tokens=MAX_OUTPUT_TOKENS)
        row = log.rows[-1]
        try:
            checked = check_answer(
                raw, sources, language, memories, bool(notes), route == "translate_selection"
            )
            if checked.status == "declined_spoiler":
                return CheckedAnswer("declined_spoiler", SPOILER_ANSWER[language]), attempt
            if checked.status in ("from_memory", "not_in_text"):  # Fixed texts need no check.
                return checked, attempt
            if repeats_memory(checked.answer, own, " ".join([question.text, *sources.values()])):
                raise InvalidAnswer(
                    "ANSWER repeats the words of a note. Write there only what the passages say, "
                    "and take an example from somewhere else.",
                    "memory_in_answer",
                )
            names = [*checked.names, *(latin_names(checked.answer) if language == "en" else [])]
            known = " ".join([asked, *sources.values(), *(m.text for m in wishes)])
            if suspects := names_only_in(names, own, known):
                async with db.reader_tx(reader_id) as conn:
                    suspects = await retrieval.not_in_book(conn, book_id, limit, suspects)
            if suspects:
                raise InvalidAnswer(
                    "The answer used a name that only a note has. Use only what the passages say.",
                    "unread_name",
                )
            if not finished:
                async with db.reader_tx(reader_id) as conn:
                    leaked = await retrieval.leaked_names(conn, book_id, limit, names, known)
                if leaked:
                    # Do not repeat the names: the correction must not teach them to the model.
                    raise InvalidAnswer(
                        "The answer used a name that the passages do not contain. "
                        "Use only what the passages say.",
                        "unread_name",
                    )
            # The ready-made button only translates. A typed question can ask for more in one go.
            if question.preset != "translate":
                checked = await _proven(sarvam, log, asked, checked, passages, attempt == budget)
            return checked, attempt
        except InvalidAnswer as problem:
            row.update(status="invalid_output", error_code=problem.code)
            messages += [
                {"role": "assistant", "content": raw[:3000] or "(empty)"},
                {
                    "role": "user",
                    "content": f"{problem} Write the full reply again in the required layout.",
                },
            ]
    return None, budget


async def _proven(
    sarvam: SarvamClient,
    log: CallLog,
    asked: str,
    checked: CheckedAnswer,
    passages: list[Passage],
    last: bool,
) -> CheckedAnswer:
    """The answer without the sentences that the passages do not show.

    When only the end has no proof, the rest is a whole answer. Another gap needs a new answer, and
    the last try loses its sentences without proof. An answer never goes out without this check:
    when the service fails here, the reader can try again.
    """
    parts = claims.sentences(checked.answer)
    bad = await claims.unproven(sarvam, log, asked, parts, [p.content for p in passages])
    if not bad:
        return checked
    kept = [part for i, part in enumerate(parts) if i not in bad]
    at_the_end = min(bad) == len(kept)
    if kept and (at_the_end or last):
        return replace(checked, answer="".join(kept).strip())
    raise InvalidAnswer(claims.UNPROVEN, "unproven_claim")


def _user_message(
    question: str,
    selected: list[tuple[Passage, str]],
    passages: list[Passage],
    wishes: list[Recalled],
    notes: list[Recalled],
) -> str:
    parts = [
        f'<passage ref="P{i}" chapter="{inert(p.chapter_title)}">\n{inert(p.content)}\n</passage>'
        for i, p in enumerate(passages, start=1)
    ]
    if selected:
        parts.append(f"<selected>\n{inert(chr(10).join(t for _, t in selected))}\n</selected>")
    if len({m.scope for m in wishes}) > 1 or (len(wishes) > 1 and any(m.pin for m in wishes)):
        parts.append(IN_ORDER)
    parts += [f"<wish>\n{inert(m.text)}\n</wish>" for m in wishes]
    if notes:
        parts.append(note_blocks(notes))
    parts.append(f"<question>\n{inert(question)}\n</question>")
    return "\n\n".join(parts)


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
            for key in ("status", "kind", "answer_language", "citations", "attempts")
        },
        "answer": saved_answer(explanation["payload"]),
        "selection": question["payload"]["selection"],
        "memories": memories,
        "cost_inr": round(log.cost_inr, 5),
    }
