"""Consolidation: read what the reader did in finished sessions, and propose memories.

One run reads one batch of events of one book. The model is called once, outside a transaction.
Then one transaction checks every proposal, writes what passes, records each outcome and marks
the events as read. If anything fails, nothing is marked, and the next trigger tries again.

An event that cannot be read is not lost and does not stop the others. Each failure that comes from
the words counts in `memory_waiting`, and the next batch is smaller. After three of them the event
stands there as exhausted. An event is marked as read only when all its proposals are decided.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field, replace
from datetime import datetime
from itertools import accumulate
from typing import Any, Literal
from uuid import UUID

import psycopg

from mitro.ai.limits import enforce_limits
from mitro.ai.prompts import DREAM_PROMPT, load
from mitro.ai.retrieval import leaked_names
from mitro.ai.sarvam import HOLD_MEMORY, CallLog, SarvamClient, SarvamError
from mitro.ai.validation import latin_names
from mitro.db import Connection, Database
from mitro.errors import ApiError
from mitro.memory import gate, meaning, writer
from mitro.memory.gate import Draft, Evidence, Memory, Proposal, Rejected
from mitro.memory.recall import (
    LANGUAGE_MEMORY,
    embed_texts,
    has_more_open,
    nearest,
    open_memories,
    source_text,
)

logger = logging.getLogger(__name__)

BATCH_EVENTS = 24
MAX_ROUNDS = 3  # Batches in one request. The next trigger continues.
# A batch with an event that failed before is smaller, so that one event cannot hold the others.
BATCH_AFTER = (BATCH_EVENTS, 6, 1)  # By the failures of an event. After these it is exhausted.
MAX_OUTPUT_TOKENS = 1200
MAX_LONG_OUTPUT_TOKENS = 3600  # One time, when the reply was cut off.
# Characters of the reader in one prompt. An event is never cut: its end can take its start back.
MAX_BATCH_CHARS = 16_000
LEASE = "3 minutes"  # A run that is older was cut off, and another one may take over.
MAX_FAILURES = 3  # After these, wait before the model is paid again.
RETRY_AFTER = "6 hours"
# Failures that the words can cause, so the same batch would fail again. All others are failures of
# the service, and they never use up the tries of an event.
_BY_WORDS = {
    "bad_layout",
    "cut_reply",
    "no_verdict",
    "http_400",
    "http_413",
    "http_422",
    "invalid_request_error",
    "unprocessable_entity_error",
}

Outcome = Literal["done", "idle", "busy", "waiting", "limited", "failed"]

# Only finished sessions, or statements outside a session. Ready-made buttons are not the
# reader's words. Answers of the model are never read here.
_PENDING = """
select e.event_id, e.event_type, e.book_id, e.payload, e.created_at, b.title as book_title,
  h.quote as noted,
  -- The reader wrote the note on a highlight again. Only its last text is what they say now. A
  -- text that was written without memory is not read, so it does not count as the last one.
  e.event_type = 'ANNOTATION_CREATED' and exists (select 1 from reader_events n
    where n.reader_id = e.reader_id and n.event_type = 'ANNOTATION_CREATED'
      and n.author = 'reader' and not n.without_memory
      and n.payload ->> 'highlight_id' = e.payload ->> 'highlight_id'
      and (n.created_at, n.event_id) > (e.created_at, e.event_id)) as rewritten,
  coalesce(w.attempts, 0) as attempts
from reader_events e
left join memory_waiting w on w.event_id = e.event_id
left join books b on b.id = e.book_id
left join highlights h on h.id::text = e.payload ->> 'highlight_id'
left join reading_sessions s on s.id = e.session_id
where e.reader_id = %(reader)s and e.author = 'reader'
  and e.event_type in ('QUESTION_ASKED', 'REFLECTION_RECORDED', 'ANNOTATION_CREATED',
    'PASSAGE_HIGHLIGHTED', 'PREFERENCE_STATED')
  and e.payload ->> 'preset' is null and not e.without_memory
  and e.payload ->> 'scope' is distinct from 'session'
  and (e.session_id is null or s.ended_at is not null)
  and not exists (select 1 from memory_checkpoints c where c.event_id = e.event_id)
  and w.exhausted is not true
order by e.created_at, e.event_id
"""


@dataclass(slots=True)
class Batch:
    run_id: UUID
    book_id: UUID | None
    book_title: str | None
    events: dict[str, Evidence]
    languages: list[Evidence]  # Choices of the answer language, oldest first.
    memories: dict[str, Memory]
    sources: dict[UUID, str | None] = field(default_factory=dict)
    # Older texts of a note that the reader wrote again. No memory is made from them, but History
    # and the look back still find them. They are marked as read together with the others.
    rewritten: list[Evidence] = field(default_factory=list)

    @property
    def event_ids(self) -> list[UUID]:
        read = [e.event_id for e in [*self.events.values(), *self.rewritten]]
        return read + [event.event_id for event in self.languages]


@dataclass(slots=True)
class Result:
    outcome: Outcome = "idle"
    events: int = 0
    accepted: int = 0
    rejected: int = 0
    reasons: list[str] = field(default_factory=list)


async def consolidate(db: Database, sarvam: SarvamClient, reader_id: UUID) -> Result:
    """Read all waiting events, batch by batch. It is safe to call at any time and in parallel."""
    total = Result()
    if not sarvam.settings.memory_enabled:
        return total
    for _ in range(MAX_ROUNDS):
        one = await _round(db, sarvam, reader_id)
        total.events += one.events
        total.accepted += one.accepted
        total.rejected += one.rejected
        total.reasons += one.reasons
        if one.outcome != "done":
            if total.outcome != "done" or one.outcome != "idle":
                total.outcome = one.outcome
            break
        total.outcome = "done"
    return total


async def _round(db: Database, sarvam: SarvamClient, reader_id: UUID) -> Result:
    log = CallLog()
    try:
        async with db.writer_tx(reader_id) as conn:
            batch = await _claim(conn, reader_id, sarvam, log)
    except ApiError:  # The limit for paid calls. The events stay unread until tomorrow.
        return Result("limited")
    if not isinstance(batch, Batch):
        return Result(batch)

    error_code = "internal"
    words_failed: str | None = None
    proposals: list[Proposal] = []
    try:
        await _find_targets(db, sarvam, log, reader_id, batch)
        proposals = await _propose(sarvam, log, batch)
        drafts, rejected = _screen(proposals, batch)
        drafts = await _only_fair(sarvam, log, batch, drafts, rejected)
        new = [draft.text if draft.action != "same" else "" for _, draft in drafts]
        # Index the reader's evidence even when the model proposed no durable fact.
        # Reuse the target search where possible, otherwise share the draft call.
        missing = [
            e
            for e in [*batch.events.values(), *batch.rewritten]
            if sarvam.settings.memory_source_index_enabled
            and e.words
            and e.event_id not in batch.sources
        ]
        texts = [source_text(e.words, e.book_words) for e in missing]
        embedded = await embed_texts(sarvam, log, [*new, *texts])
        vectors = embedded[: len(new)]
        for event, vector in zip(missing, embedded[len(new) :], strict=True):
            batch.sources[event.event_id] = vector
        async with db.writer_tx(reader_id) as conn:
            result = await _commit(conn, reader_id, batch, drafts, vectors, rejected)
        # Counts and reason codes only: no words of the reader go to the operational log.
        logger.info(
            "memory run %s: %d events, %d accepted, %d rejected",
            batch.run_id,
            result.events,
            result.accepted,
            result.rejected,
        )
        return result
    except SarvamError as error:
        error_code = f"{error.service}_unavailable"
        words_failed = error.code if error.code in _BY_WORDS else None
    except gate.BadLayout:
        error_code = words_failed = "bad_layout"
    except psycopg.Error as error:
        # For example, the reader deleted an event in this moment. The next run reads the rest.
        error_code = f"db_{error.sqlstate or 'error'}"
        if (error.sqlstate or "")[:2] in ("22", "23"):  # The database refuses this content.
            words_failed = error_code.lower()
    finally:
        async with db.writer_tx(reader_id) as conn:
            await writer.lock(conn, reader_id)
            await log.save(conn, reader_id)
            ended = await conn.execute(
                "update memory_runs set status = 'failed', error_code = %s,"
                " finished_at = clock_timestamp() where id = %s and status = 'running'",
                (error_code, batch.run_id),
            )
            # Without a row it is done, or another run has the events now.
            if ended.rowcount and words_failed:
                await _wait(conn, reader_id, batch, batch.event_ids, words_failed, len(proposals))
    logger.warning("memory run %s failed: %s", batch.run_id, error_code)
    return Result("failed")


async def _claim(
    conn: Connection, reader_id: UUID, sarvam: SarvamClient, log: CallLog
) -> Batch | Outcome:
    """Take the oldest unread events of one book. Only one run at a time holds a reader."""
    # Wait for a run that is about to commit. Without this, its events still look unread here.
    await writer.lock(conn, reader_id)
    rows = await (await conn.execute(_PENDING, {"reader": reader_id})).fetchall()
    if not rows:
        return "idle"
    rows = _fitting([r for r in rows if r["book_id"] == rows[0]["book_id"]][:BATCH_EVENTS])
    await conn.execute(
        "update memory_runs set status = 'failed', error_code = 'cut_off', finished_at = now()"
        f" where reader_id = %s and status = 'running' and started_at < now() - interval '{LEASE}'",
        (reader_id,),
    )
    failures = await (
        await conn.execute(
            "select count(*) as n from memory_runs where reader_id = %(reader)s"
            f" and status = 'failed' and started_at > now() - interval '{RETRY_AFTER}'"
            " and started_at > coalesce((select max(started_at) from memory_runs"
            "   where reader_id = %(reader)s and status = 'done'), '-infinity')",
            {"reader": reader_id},
        )
    ).fetchone()
    if failures and failures["n"] >= MAX_FAILURES:
        return "waiting"
    languages = [
        _evidence(row) for row in rows if row["payload"].get("preference") == "answer_language"
    ]
    events = {
        f"E{i}": _evidence(row)
        for i, row in enumerate(
            (
                r
                for r in rows
                if r["payload"].get("preference") != "answer_language" and not r["rewritten"]
            ),
            start=1,
        )
    }
    run = await (
        await conn.execute(
            "insert into memory_runs (reader_id, prompt_version, events) values (%s, %s, %s)"
            " on conflict do nothing returning id",
            (reader_id, DREAM_PROMPT, len(rows)),
        )
    ).fetchone()
    if run is None:
        return "busy"
    if any(e.words for e in events.values()):
        await enforce_limits(conn, reader_id, sarvam, log, HOLD_MEMORY)
    return Batch(
        run_id=run["id"],
        book_id=rows[0]["book_id"],
        book_title=rows[0]["book_title"],
        events=events,
        languages=languages,
        memories={},
        rewritten=[_evidence(row) for row in rows if row["rewritten"]],
    )


async def _find_targets(
    db: Database, sarvam: SarvamClient, log: CallLog, reader_id: UUID, batch: Batch
) -> None:
    """The memories that these events can change. An old one about the same topic is one of them.

    The vectors are paid for only when there are more memories than the prompt can hold.
    """
    if not any(e.words for e in batch.events.values()):
        return
    async with db.reader_tx(reader_id) as conn:
        crowded = await has_more_open(conn, reader_id, batch.book_id)
        known = [] if crowded else await open_memories(conn, reader_id, batch.book_id)
    if crowded:
        # A correction can come at the end of a long note. Keep the full target
        # search, reusing it only when it also represents the bounded source.
        texts = [f"{e.words} {e.book_words[:300]}".strip() for e in batch.events.values()]
        vectors = await embed_texts(sarvam, log, texts)
        for event, text, vector in zip(batch.events.values(), texts, vectors, strict=True):
            if (
                sarvam.settings.memory_source_index_enabled
                and event.words
                and text == source_text(event.words, event.book_words).strip()
            ):
                batch.sources[event.event_id] = vector
        async with db.reader_tx(reader_id) as conn:
            known = await open_memories(
                conn, reader_id, batch.book_id, list(zip(texts, vectors, strict=True))
            )
    batch.memories = {f"M{i}": m for i, m in enumerate(known, start=1)}


def _fitting(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The first events that fit in one prompt, at least one. The others wait for the next batch."""
    sizes = accumulate(len(_evidence(row).words) for row in rows)
    most = accumulate((BATCH_AFTER[row["attempts"]] for row in rows), min)
    return [
        row
        for i, (row, size, events) in enumerate(zip(rows, sizes, most, strict=True))
        if i == 0 or (size <= MAX_BATCH_CHARS and i < events)
    ]


def _evidence(row: dict[str, Any]) -> Evidence:
    payload = row["payload"]
    words = {
        "QUESTION_ASKED": payload.get("question"),
        "REFLECTION_RECORDED": payload.get("text"),
        "ANNOTATION_CREATED": payload.get("note"),
        "PREFERENCE_STATED": payload.get("value"),
    }.get(row["event_type"])
    book_words = payload.get("selection") or payload.get("quote") or row["noted"]
    return Evidence(
        event_id=row["event_id"],
        event_type=row["event_type"],
        words=words or "",
        book_words=book_words or "",
        created_at=row["created_at"],
        # Words from the field for wishes count in every book, unless the reader chose this one.
        counts_in=row["book_id"]
        if row["event_type"] != "PREFERENCE_STATED" or payload.get("scope") == "book"
        else None,
    )


async def _propose(sarvam: SarvamClient, log: CallLog, batch: Batch) -> list[Proposal]:
    """One call. A reply that cannot be read gets one correction, like an answer. One that was cut
    off is asked for again with more room: the ideas after the cut are not known."""
    if not any(e.words for e in batch.events.values()):
        return []  # Highlights alone need no memory, and no model.
    messages = [
        {"role": "system", "content": load(DREAM_PROMPT)},
        {"role": "user", "content": user_message(batch)},
    ]
    room, corrected = MAX_OUTPUT_TOKENS, False
    while True:
        try:
            raw = await sarvam.chat(
                messages, log, prompt_version=DREAM_PROMPT, max_tokens=room, whole=True
            )
        except SarvamError as error:
            if error.code != "cut_reply" or room == MAX_LONG_OUTPUT_TOKENS:
                raise
            room = MAX_LONG_OUTPUT_TOKENS
            continue
        try:
            return gate.parse(raw)
        except gate.BadLayout as problem:
            log.rows[-1].update(status="invalid_output", error_code="bad_layout")
            if corrected:
                raise
            corrected = True
            messages += [
                {"role": "assistant", "content": raw[:3000] or "(empty)"},
                {"role": "user", "content": f"{problem} Write the full reply again."},
            ]


_TYPE_NAMES = {
    "QUESTION_ASKED": "question",
    "REFLECTION_RECORDED": "reflection",
    "ANNOTATION_CREATED": "note",
    "PASSAGE_HIGHLIGHTED": "highlight",
    "PREFERENCE_STATED": "preference",
}


def user_message(batch: Batch) -> str:
    lines = [f"Book: {inert(batch.book_title or 'none')}", "", "MEMORIES"]
    lines += [
        f'<memory id="{ref}" kind="{m.kind}">{inert(m.text)}</memory>'
        for ref, m in batch.memories.items()
    ] or ["(none)"]
    lines += ["", "NEW EVENTS"]
    for ref, event in batch.events.items():
        about = f"<about>{inert(event.book_words[:300])}</about>" if event.book_words else ""
        lines.append(
            f'<event id="{ref}" type="{_TYPE_NAMES[event.event_type]}">'
            f"{inert(event.words)}{about}</event>"
        )
    return "\n".join(lines)


def inert(text: str) -> str:
    """Stop the reader's words and the book from closing or opening our own tags."""
    text = " ".join(text.split())
    return re.sub(r"<(?=/?(?:event|memory|about)\b)", "(", text, flags=re.IGNORECASE)


def _screen(
    proposals: list[Proposal], batch: Batch
) -> tuple[list[tuple[Proposal, Draft]], list[tuple[Proposal, str]]]:
    drafts: list[tuple[Proposal, Draft]] = []
    rejected: list[tuple[Proposal, str]] = []
    outdated: set[UUID] = set()
    for proposal in proposals:
        try:
            drafts.append((proposal, gate.check(proposal, batch.events, batch.memories)))
        except Rejected as problem:
            rejected.append((proposal, problem.reason))
            if problem.reason == "older_statement":
                outdated |= {batch.events[ref].event_id for ref, _ in proposal.quotes}
    drafts = _one_target(drafts, rejected)
    # A typed preference is remembered in the reader's exact words, also when the model skipped
    # it. The model only decides whether it replaces an older one. A wish that is older than the
    # one it would replace does not come back beside it.
    used = outdated | {
        e.event_id
        for _, draft in drafts
        if draft.kind == "preference" or draft.action == "retract"
        for e in draft.evidence
    }
    for ref, event in batch.events.items():
        if event.event_type == "PREFERENCE_STATED" and event.event_id not in used:
            exact, draft = _exact(ref, event)
            try:
                gate.check_safe(draft.text)
                drafts.append((exact, draft))
            except Rejected as problem:
                rejected.append((exact, problem.reason))
    return drafts, rejected


def _exact(ref: str, event: Evidence) -> tuple[Proposal, Draft]:
    """A typed wish in the words of the reader."""
    text = " ".join(event.words.split())[: gate.MAX_PREFERENCE]
    exact = Proposal("add", kind="preference", quotes=((ref, text),), text=text)
    quote = event.words.strip()[: gate.MAX_PREFERENCE]
    return exact, Draft("add", "preference", text, (event,), quotes=((event.event_id, quote),))


def _one_target(
    drafts: list[tuple[Proposal, Draft]], rejected: list[tuple[Proposal, str]]
) -> list[tuple[Proposal, Draft]]:
    """A thought replaces one memory: the one with the most of its words. The model sometimes
    replaced a memory about something else with it too, or took one away with the same quote."""
    # A new view that the gate refused is a view all the same. A new wish can end an older one.
    views = {p.quotes for p, _ in [*drafts, *rejected] if p.action != "retract"}
    views -= {p.quotes for p, d in drafts if (d.action, d.kind) == ("retract", "preference")}
    best: dict[str, tuple[bool, int, int]] = {}
    for i, (_, draft) in enumerate(drafts):
        if draft.action == "update" and draft.target:
            near = len(gate.words_of(draft.text) & gate.words_of(draft.target.text))
            best[draft.text] = max(best.get(draft.text, (False, -1, 0)), (draft.related, near, -i))
    kept = []
    for i, (proposal, draft) in enumerate(drafts):
        if draft.action == "update" and best[draft.text][2] != -i:
            rejected.append((proposal, "duplicate"))
        elif draft.action == "retract" and proposal.quotes in views:
            rejected.append((proposal, "not_taken_back"))
        else:
            kept.append((proposal, draft))
    return kept


async def _only_fair(
    sarvam: SarvamClient,
    log: CallLog,
    batch: Batch,
    drafts: list[tuple[Proposal, Draft]],
    rejected: list[tuple[Proposal, str]],
) -> list[tuple[Proposal, Draft]]:
    """Leave out each sentence of the model that does not say what the reader said.

    First `_only_related` decides which memories a draft may close. The model often writes a new
    version when the reader only said the same again. So the check reads the older sentence too.
    When it still says what the reader says now, and the new sentence adds nothing to it, the words
    are one more source for it. The exact words of the reader need no check. When the service fails
    here, the run fails and comes again: a sentence is never saved without its check.
    """
    drafts = await _only_related(sarvam, log, batch, drafts, rejected)
    asked_relation = sarvam.settings.memory_relation_check_enabled
    claims: list[meaning.Claim] = []
    asked: dict[int, tuple[int, int | None]] = {}  # The claims of each draft: its own, the older.
    for i, (_, draft) in enumerate(drafts):
        # A repetition that the relation check found has no sentence of its own.
        if draft.action == "retract" or draft.kind == "preference" or not draft.text:
            continue
        sources = [(e.words, e.book_words) for e in draft.evidence]
        target, older = draft.target, None
        if target:
            known = draft.closes and asked_relation  # Then this question has its answer already.
            if not known and gate.can_support(target, draft.evidence):
                older = len(claims)
                claims.append(meaning.Claim(target.text, sources, own=target.stated))
            before = target.text if draft.action == "update" else None
            claim = meaning.Claim(draft.text, sources, before)
        else:
            claim = meaning.Claim(draft.text, sources)
        asked[i] = (len(claims), older)
        claims.append(claim)
    verdicts = await meaning.check(sarvam, log, claims)
    # One verdict took a few reversals for a repetition. So a link needs a second one. "Still a
    # promise, but she will break it" agrees with the older sentence and is a new view all the same.
    links = [(i, n) for i, (_, n) in asked.items() if n is not None and verdicts[n] == "fair"]
    second: list[meaning.Claim] = []
    for i, n in links:
        second += [claims[n], meaning.Claim(drafts[i][1].text, [(claims[n].text, "")])]
    again = await meaning.check(sarvam, log, second)
    for place, (_, n) in enumerate(links):
        if again[2 * place : 2 * place + 2] != ["fair", "fair"]:
            verdicts[n] = "changed"
    fair = []
    for i, (proposal, draft) in enumerate(drafts):
        own, older = asked.get(i, (None, None))
        if older is not None and verdicts[older] == "fair":
            fair.append((proposal, replace(draft, action="same")))
        elif own is None or verdicts[own] == "fair":
            if draft.action == "same" and draft.text:  # A thought of its own after all.
                draft = draft.beside()
            fair.append((proposal, draft))
        else:
            changed = verdicts[own] == "changed"
            rejected.append((proposal, "changed_meaning" if changed else "unclear_meaning"))
    return _in_time(fair, rejected)


async def _only_related(
    sarvam: SarvamClient,
    log: CallLog,
    batch: Batch,
    drafts: list[tuple[Proposal, Draft]],
    rejected: list[tuple[Proposal, str]],
) -> list[tuple[Proposal, Draft]]:
    """A draft closes its target only when the new words do that to it. Otherwise nothing closes:
    a new view stands beside the older one, and a retraction is refused."""
    said = await _relations(sarvam, log, drafts)
    refs = {event.event_id: ref for ref, event in batch.events.items()}
    kept = []
    for i, (proposal, draft) in enumerate(drafts):
        verdict = said.get(i)
        if verdict is None or verdict == "replaces":
            kept.append((proposal, draft))
        elif draft.action == "retract":
            rejected.append((proposal, _NOT_CLOSED[verdict]))
            source = draft.evidence[0]
            if source.event_type == "PREFERENCE_STATED" and not gate.is_order(source.words):
                kept.append(_exact(refs[source.event_id], source))  # A typed wish always counts.
        elif verdict == "refines":
            kept.append((proposal, draft))
        elif (
            verdict == "repeats" and draft.target and gate.deny_alike(draft.target, draft.evidence)
        ):
            kept.append((proposal, replace(draft, action="same", text="")))
        else:  # Also a "repetition" where only one of the two has a "not".
            kept.append((proposal, draft.beside()))
    return kept


_NOT_CLOSED = {
    "refines": "not_taken_back",
    "repeats": "not_taken_back",
    "unrelated": "not_related",
    "unclear": "unclear_relation",
}


async def _relations(
    sarvam: SarvamClient, log: CallLog, drafts: list[tuple[Proposal, Draft]]
) -> dict[int, meaning.Relation]:
    """What the new words do to the target of each draft that would close it.

    The words that both have decide first (`gate.is_about`), and no model can allow what they
    refuse. With the flag, one question for all that is left. Without it, a model is asked only if
    the reader takes a thought back, or says "I was wrong" and no word names the memory.
    """
    closing = [(i, d, d.target) for i, (_, d) in enumerate(drafts) if d.closes and d.target]
    if sarvam.settings.memory_relation_check_enabled:
        apart: dict[int, meaning.Relation] = {
            i: "unrelated" for i, d, _ in closing if not d.related
        }
        closing = [item for item in closing if item[1].related]
        pairs = [
            meaning.Pair(t.text, [(e.words, e.book_words) for e in d.deciding], own=t.stated)
            for _, d, t in closing
        ]
        verdicts = await meaning.relations(sarvam, log, pairs)
        return apart | {i: verdict for (i, _, _), verdict in zip(closing, verdicts, strict=True)}
    # The model sometimes takes a memory back with words about something else.
    backs = [
        (i, t.text, " ".join(e.words for e in d.deciding))
        for i, d, t in closing
        if d.kind != "preference"
        and (d.action == "retract" or (d.related and gate.needs_a_look(d)))
    ]
    answers = await meaning.taken_back(sarvam, log, [(text, words) for _, text, words in backs])
    kept = {i for (i, _, _), back in zip(backs, answers, strict=True) if not back}
    return {
        i: ("repeats" if d.action == "retract" else "unrelated")
        if i in kept
        else ("replaces" if d.related else "unrelated")
        for i, d, _ in closing
    }


def _in_time(
    drafts: list[tuple[Proposal, Draft]], rejected: list[tuple[Proposal, str]]
) -> list[tuple[Proposal, Draft]]:
    """Put the drafts in the order in which the reader spoke, with one closing for each memory.

    The model can write them in any order. The newest words about a memory count: an older view
    does not close what the reader said again after it, and of two new versions the last one stays.
    """
    drafts = sorted(drafts, key=lambda item: max(e.created_at for e in item[1].deciding))
    again: dict[UUID, datetime] = {}  # When the reader said the same as an older memory.
    last: dict[UUID, tuple[datetime, int]] = {}
    for i, (_, draft) in enumerate(drafts):
        if draft.target and (newest := draft.newest_statement):
            if draft.closes:
                known = last.get(draft.target.id)
                if known is None or newest > known[0]:
                    last[draft.target.id] = (newest, i)
            else:
                again[draft.target.id] = max(newest, again.get(draft.target.id, newest))
    for _, draft in drafts:  # The model can also repeat an older memory as a new one.
        for target in (d.target for _, d in drafts if d.closes and d.target):
            newest = draft.newest_statement
            if draft.action == "add" and newest and gate.same_words(draft.text, target.text):
                again[target.id] = max(newest, again.get(target.id, newest))
    kept = []
    for i, (proposal, draft) in enumerate(drafts):
        if draft.closes and draft.target and (newest := draft.newest_statement):
            time, winner = last[draft.target.id]
            repeated = again.get(draft.target.id)
            reason = None
            if repeated and newest <= repeated:
                reason = "older_statement"
            elif i != winner and newest == time and draft.action == "update":
                draft = draft.beside()  # Two new thoughts in one text. Neither is the older one.
            elif i != winner:
                reason = "stale_revision"
            if reason:
                rejected.append((proposal, reason))
                continue
        kept.append((proposal, draft))
    return kept


async def _commit(
    conn: Connection,
    reader_id: UUID,
    batch: Batch,
    drafts: list[tuple[Proposal, Draft]],
    vectors: list[str | None],
    rejected: list[tuple[Proposal, str]],
) -> Result:
    await writer.lock(conn, reader_id)
    run = await (
        await conn.execute(
            "select status from memory_runs where id = %s and reader_id = %s for update",
            (batch.run_id, reader_id),
        )
    ).fetchone()
    if run is None or run["status"] != "running":
        return Result("busy")  # The lease ran out, and another run has these events now.

    # The reader can change a memory during the calls. Then the words that were compared with it
    # are read again, together with what is there now. All proposals from these words wait, so that
    # nothing is written two times.
    waiting: set[UUID] = set()
    while True:
        supplied: dict[str, list[str]] = {}  # The memories that each event is behind.
        ready = [_events_of(draft).isdisjoint(waiting) for _, draft in drafts]
        try:
            async with conn.transaction():
                written = await _write_all(conn, reader_id, batch, drafts, vectors, ready, supplied)
            break
        except _Stale as late:
            waiting |= late.events
            while more := {
                event
                for _, draft in drafts
                if not (_events_of(draft) <= waiting or _events_of(draft).isdisjoint(waiting))
                for event in _events_of(draft) - waiting
            }:
                waiting |= more
    outcomes: list[_Decided] = [(p, "rejected", reason, None) for p, reason in rejected]
    outcomes += written
    accepted = sum(outcome == "accepted" for _, outcome, _, _ in outcomes)
    if batch.languages:
        batch.languages = await _older_choices(conn, reader_id, batch.languages)
        chosen, new = await _remember_language(conn, reader_id, batch.languages)
        accepted += new
        if chosen:
            supplied |= {str(e.event_id): [str(chosen)] for e in batch.languages}

    await _record(conn, reader_id, batch, outcomes)
    if waiting:
        await _wait(conn, reader_id, batch, list(waiting), "stale_revision", ready.count(False))
    read = [event_id for event_id in batch.event_ids if event_id not in waiting]
    await conn.execute(
        "insert into memory_checkpoints (event_id, reader_id, run_id, memory_ids, source_embedding)"
        " select e.event_id, e.reader_id, %s, array(select jsonb_array_elements_text("
        "   %s::jsonb -> e.event_id::text)::uuid),"
        "   (%s::jsonb ->> e.event_id::text)::extensions.vector from reader_events e"
        " where e.reader_id = %s and e.event_id = any(%s)",
        (
            batch.run_id,
            json.dumps(supplied),
            json.dumps({str(k): v for k, v in batch.sources.items()}),
            reader_id,
            read,
        ),
    )
    reasons = [reason for _, outcome, reason, _ in outcomes if outcome == "rejected" and reason]
    await conn.execute(
        "update memory_runs set status = 'done', accepted = %s, rejected = %s,"
        " finished_at = clock_timestamp() where id = %s",
        (accepted, len(reasons), batch.run_id),
    )
    return Result("done", len(read), accepted, len(reasons), reasons)


# A proposal, its outcome, the reason when it is not accepted, and its memory.
_Decided = tuple[Proposal, Literal["accepted", "rejected", "deferred"], str | None, UUID | None]


class _Stale(Exception):
    """A memory changed after these events were compared with it."""

    def __init__(self, events: set[UUID]) -> None:
        super().__init__("stale_revision")
        self.events = events


def _events_of(draft: Draft) -> set[UUID]:
    return {event.event_id for event in draft.evidence}


async def _write_all(
    conn: Connection,
    reader_id: UUID,
    batch: Batch,
    drafts: list[tuple[Proposal, Draft]],
    vectors: list[str | None],
    ready: list[bool],
    supplied: dict[str, list[str]],
) -> list[_Decided]:
    decided: list[_Decided] = []
    for (proposal, draft), vector, now in zip(drafts, vectors, ready, strict=True):
        if not now:
            decided.append((proposal, "deferred", "stale_revision", None))
            continue
        try:
            try:
                memory_id = await _write(conn, reader_id, batch, draft, vector)
                closed = None
            except gate.Restated as again:
                memory_id = again.memory.id
                closed = await _link(conn, reader_id, draft, again, supplied)
            decided.append((proposal, "accepted", None, memory_id))
            for event in draft.evidence:
                names = supplied.setdefault(str(event.event_id), [])
                names += [str(id_) for id_ in (memory_id, closed) if id_]
        except Rejected as problem:
            if problem.reason == "stale_revision":
                raise _Stale(_events_of(draft)) from problem
            decided.append((proposal, "rejected", problem.reason, None))
    return decided


async def _record(
    conn: Connection, reader_id: UUID, batch: Batch, outcomes: list[_Decided]
) -> None:
    """What became of each proposal: codes only, and no words."""
    for proposal, outcome, reason, memory_id in outcomes:
        await conn.execute(
            "insert into memory_proposals (reader_id, run_id, action, kind, outcome, reason,"
            " memory_id) values (%s, %s, %s, %s, %s, %s, %s)",
            (
                reader_id,
                batch.run_id,
                # The table counts a repeated thought with the new ones, as before `dream_v3`.
                "add" if proposal.action == "same" else proposal.action,
                proposal.kind if proposal.kind in gate.KINDS else None,
                outcome,
                reason,
                memory_id,
            ),
        )


async def _wait(
    conn: Connection,
    reader_id: UUID,
    batch: Batch,
    event_ids: list[UUID],
    reason: str,
    unresolved: int,
) -> None:
    """Count one more try for events that stay unread. The caller holds the lock of the reader, so
    a deletion of the events waits, and one that is gone gets no row."""
    await conn.execute(
        "insert into memory_waiting as w (event_id, reader_id, run_id, reason, unresolved)"
        " select e.event_id, e.reader_id, %s, %s, %s from reader_events e"
        " where e.reader_id = %s and e.event_id = any(%s) and not e.without_memory"
        " and not exists (select 1 from memory_checkpoints c where c.event_id = e.event_id)"
        " on conflict (event_id) do update set attempts = least(w.attempts + 1, 3),"
        " run_id = excluded.run_id, reason = excluded.reason,"
        " unresolved = excluded.unresolved, updated_at = clock_timestamp()",
        (batch.run_id, reason, unresolved, reader_id, event_ids),
    )


async def _write(
    conn: Connection, reader_id: UUID, batch: Batch, draft: Draft, vector: str | None
) -> UUID:
    """Write one draft. `Restated`: a memory in use has the claim already."""
    if draft.action == "same":
        assert draft.target is not None
        if not await writer.in_use(conn, reader_id, draft.target.id):
            raise Rejected("stale_revision")
        raise gate.Restated(draft.target)
    if draft.action != "retract":
        near = await nearest(conn, reader_id, batch.book_id, draft.text, vector)
        gate.check_against(draft, near)
        await _check_names(conn, reader_id, batch, draft)
    try:
        return await writer.apply(conn, reader_id, draft, batch.book_id, vector)
    except Rejected:
        # The reader changed the older memory during the call. A typed wish still counts.
        if draft.action != "update" or not _is_typed(draft):
            raise
        draft = replace(draft, action="add", target=None)
        near = await nearest(conn, reader_id, batch.book_id, draft.text, vector)
        gate.check_against(draft, near)
        return await writer.apply(conn, reader_id, draft, batch.book_id, vector)


async def _link(
    conn: Connection,
    reader_id: UUID,
    draft: Draft,
    again: gate.Restated,
    supplied: dict[str, list[str]],
) -> UUID | None:
    """One memory, and one more source. A deletion of the memory reaches this source too.

    When the words also gave up another view, that one closes, and its id is returned.
    """
    known = again.memory.id
    if known == draft.refused:  # Near vectors do not outvote the check.
        raise again
    closes = draft.target if draft.closes else None
    if closes and not await writer.in_use(conn, reader_id, closes.id):
        raise Rejected("stale_revision")
    sources = [e.event_id for e in draft.evidence]
    if not await writer.support(conn, reader_id, known, sources):
        for source in sources:
            supplied.setdefault(str(source), []).append(str(known))
        raise again  # It is full. Without its source, the change is not made.
    await writer.quote(conn, reader_id, known, draft.quotes)
    if closes is None:
        return None
    back = Draft("retract", closes.kind, "", draft.evidence, closes, closing=draft.closing)
    return await writer.apply(conn, reader_id, back, None, None)


def _is_typed(draft: Draft) -> bool:
    return any(e.event_type == "PREFERENCE_STATED" for e in draft.evidence)


async def _check_names(conn: Connection, reader_id: UUID, batch: Batch, draft: Draft) -> None:
    """A name that the book uses only later comes from the model, not from the reader."""
    if draft.kind == "preference" or batch.book_id is None:
        return
    row = await (
        await conn.execute(
            "select furthest_seq, completed_at from reading_progress"
            " where reader_id = %s and book_id = %s",
            (reader_id, batch.book_id),
        )
    ).fetchone()
    if row is None or row["completed_at"]:
        return
    known = " ".join(f"{e.words} {e.book_words}" for e in batch.events.values())
    names = latin_names(draft.text)
    if await leaked_names(conn, batch.book_id, row["furthest_seq"], names, known):
        raise Rejected("unread_name")


async def _older_choices(
    conn: Connection, reader_id: UUID, choices: list[Evidence]
) -> list[Evidence]:
    """These choices, and before them the older unread ones, also of a session that is still open.

    The last choice settles them all. So an older one does not come back when its session ends.
    """
    rows = await conn.execute(
        "select e.event_id, e.event_type, e.book_id, e.payload, e.created_at, null as noted"
        " from reader_events e where e.reader_id = %s and e.author = 'reader'"
        " and e.event_type = 'PREFERENCE_STATED' and not e.without_memory"
        " and e.payload ->> 'preference' = 'answer_language'"
        " and e.payload ->> 'scope' is distinct from 'session'"
        " and e.created_at <= %s and e.event_id <> all(%s)"
        " and not exists (select 1 from memory_checkpoints c where c.event_id = e.event_id)",
        (reader_id, choices[-1].created_at, [c.event_id for c in choices]),
    )
    older = [_evidence(row) for row in await rows.fetchall()]
    return sorted([*older, *choices], key=lambda c: (c.created_at, c is choices[-1]))


async def _remember_language(
    conn: Connection, reader_id: UUID, choices: list[Evidence]
) -> tuple[UUID | None, bool]:
    """The language switch is a fact and needs no model. The last choice replaces the older one.

    Return the memory that holds the last choice, and whether it is new. The checkpoint of each
    choice names it. So an older choice is read again when the evidence of the last one is deleted,
    and is not when the reader forgets, stops or corrects the memory.
    """
    choice = choices[-1]
    text = LANGUAGE_MEMORY.get(choice.words)
    current = await (
        await conn.execute(
            "select id, text from memories where reader_id = %s and status = 'active'"
            " and kind = 'preference' and text = any(%s)",
            (reader_id, list(LANGUAGE_MEMORY.values())),
        )
    ).fetchone()
    known = current["id"] if current else None
    newer = await conn.execute(
        # A choice in a session is read when the session ends, so a newer one can be read before.
        "select 1 from reader_events e join reader_events n on n.reader_id = e.reader_id"
        " and n.event_type = 'PREFERENCE_STATED' and n.created_at > e.created_at"
        " and n.payload ->> 'preference' = 'answer_language'"
        " join memory_checkpoints c on c.event_id = n.event_id"
        " where e.reader_id = %s and e.event_id = %s and not n.without_memory limit 1",
        (reader_id, choice.event_id),
    )
    if await newer.fetchone() or text is None:
        return known, False
    # Hindi, then Kannada and Hindi again: the last choice gets a version of its own, so that its
    # deletion gives Kannada back.
    if current and current["text"] == text and all(c.words == choice.words for c in choices):
        return known, False
    made = await writer.add(
        conn,
        reader_id,
        kind="preference",
        text=text,
        event_ids=[choice.event_id],
        book_id=None,
        vector=None,
        supersedes=known,
        closing=(choice,),
    )
    return made, True
