"""What the reader said, in the reader's own words. No model writes or sees them here.

A sentence that a model writes about a reader can be wrong: a translation made a grandfather into a
grandmother. The saved words of the reader cannot.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence
from datetime import timedelta
from itertools import pairwise
from typing import Any
from uuid import UUID

from mitro.ai.prompts import OWN_WORDS_PROMPT
from mitro.ai.retrieval import SearchQuery
from mitro.ai.sarvam import CallLog, SarvamClient, SarvamError
from mitro.db import Connection
from mitro.languages import texts
from mitro.memory import insights, recall
from mitro.memory.intent import asks_for
from mitro.memory.when import When, asks_change, asks_first

MAX_CHARS = 150
MAX_SAVED = 8  # The saved words that one call judges.
MAX_READ = 60  # The newest and the closest ones, from which those are taken.
MAX_FIRST = 3  # The oldest ones that name the thing, for "when did I first ...?".
MAX_NAMED = 15  # Older ones that share a word with the question. They can have no memory.
VAGUE = 40  # "What does this mean?" says little without the words that the reader selected.

EVERYWHERE = When()
_COMMON = frozenset(
    "about what when where which that this said asked think thought wrote noted before earlier have"
    " with from does tell remind maine kaha tha naanu nanna bagge baare".split()
)
_FRAMES = {kind: texts(f"own.{kind}") for kind in ("asked", "noted", "marked")}

# Expand each memory once. Repeated correlated searches for every event become
# quadratic on long histories. A source of several memories still gets one vote.
_HISTORY = """
    with links as materialized (
      select m.id, m.status, unnest(m.event_ids) as event_id, {similarity} as similarity
      from memories m where m.reader_id = %(reader)s
      union all
      select m.id, m.status, s.event_id, {similarity} from memory_support s
        join memories m on m.id = s.memory_id
        where s.reader_id = %(reader)s and m.reader_id = %(reader)s
    ), history as materialized (
      select l.event_id, bool_or(l.status = 'active') as live,
        array_agg(l.id) filter (where l.status = 'active') as topics,
        max(l.similarity) filter (where l.status = 'active') as similarity,
        bool_or(l.status = 'retracted' or (l.status = 'superseded' and not exists (
          select 1 from memories n where n.reader_id = %(reader)s
            and n.supersedes_id = l.id and n.event_ids @> array[l.event_id]))) as hidden
      from links l group by l.event_id
    )"""
# The reader's own events that may be shown. An event stays hidden when the reader or a later
# statement took its memory back, when the reader corrected that memory, and when the reader deleted
# it. The checkpoint of an event names the memories that came from it. An older checkpoint can have
# no names. Then an accepted proposal without a memory hides every event of its run. An event that
# still has an active memory is never hidden.
_ALLOWED = """
  e.reader_id = %(reader)s and e.author = 'reader' and e.payload ->> 'preset' is null
  and not e.without_memory
  and (e.event_type in ('QUESTION_ASKED', 'REFLECTION_RECORDED', 'ANNOTATION_CREATED',
      'PASSAGE_HIGHLIGHTED', 'MEMORY_CORRECTED')
    or (e.event_type = 'PREFERENCE_STATED' and e.payload ->> 'preference' = 'in_own_words'))
  and history.hidden is not true
  and (history.live
    or not exists (select 1 from memory_checkpoints c where c.event_id = e.event_id
      and case when c.memory_ids is null
        then exists (select 1 from memory_proposals p
          where p.run_id = c.run_id and p.outcome = 'accepted' and p.memory_id is null)
        else exists (select 1 from unnest(c.memory_ids) as s (id)
          where not exists (select 1 from memories m where m.id = s.id)) end))"""

_SAVED = """select e.event_id, e.event_type, e.created_at, e.passage_id, p.seq,
    p.chapter_title, e.book_id, b.title as book_title,
    coalesce(e.payload ->> 'question', e.payload ->> 'text', e.payload ->> 'note',
      e.payload ->> 'value', e.payload ->> 'quote') as words,
    case when e.event_type <> 'PASSAGE_HIGHLIGHTED'
      then coalesce(e.payload ->> 'selection', h.quote) end as about{more}
  from reader_events e
  left join history on history.event_id = e.event_id
  left join lateral (
    select a.book_id, a.seq, c.title as chapter_title from passages a
    left join chapters c on c.id = a.chapter_id
    where e.passage_id is not null and a.id = e.passage_id limit 1
  ) p on true
  left join books b on b.id = e.book_id
  left join highlights h on h.id = case
    when e.payload ->> 'highlight_id' ~ '^[0-9a-f]{{8}}(-[0-9a-f]{{4}}){{3}}-[0-9a-f]{{12}}$'
    then (e.payload ->> 'highlight_id')::uuid end and h.reader_id = e.reader_id"""


async def saved(
    conn: Connection,
    reader_id: UUID,
    book_id: UUID,
    query: SearchQuery,
    before: UUID | None,
    asked: str = "",
    limit_seq: int | None = None,
    when: When = EVERYWHERE,
    only_book: bool = False,
    *,
    source_index: bool = False,
) -> list[dict[str, Any]]:
    """What the reader said, asked or marked in this book, also when no memory was made of it.

    `before` is the question of now. The place of the reader does not matter: their own words
    cannot spoil the book. But when the reader chose an earlier limit, the words that they said
    after they had read on stay out.

    `when` removes every other day or session before anything is ranked. `only_book` leaves out what
    the reader said outside of any book.
    """
    if when.nowhere:
        return []
    near = recall.as_vector(query.english_vector) if query.english_vector else None
    original = (
        recall.as_vector(query.vector)
        if query.vector != query.english_vector and query.vector
        else None
    )
    # Rank eligible events before the shortlist. A summary may never have existed.
    history = _HISTORY.format(
        similarity="1 - (m.embedding operator(extensions.<=>) %(vector)s::extensions.vector)"
    )
    change = asks_change(asked) or asks_change(query.english)
    more = (
        ", s.source_score, history.topics,"
        " lead(e.event_id) over (partition by e.book_id, e.session_id"
        " order by e.created_at, e.event_id) as following,"
        " greatest(s.source_score, history.similarity) as closeness"
    )
    # Use one checkpoint lookup per event. A materialized score table can
    # otherwise be scanned from the start for every note under row security.
    source = """
      left join lateral (select greatest(
        1 - (source_embedding operator(extensions.<=>) %(vector)s::extensions.vector),
        1 - (source_embedding operator(extensions.<=>) %(original)s::extensions.vector)
      ) as source_score from memory_checkpoints
      where %(source_index)s and reader_id = e.reader_id and event_id = e.event_id
      limit 1) s on true"""
    rows = await (
        await conn.execute(
            f"{history}, found as ({_SAVED.format(more=more)} {source} where {_ALLOWED}"
            "  and (e.book_id = %(book)s or (e.book_id is null and not %(only_book)s))"
            "  and (%(before)s::uuid is null or e.event_id <> %(before)s)"
            f"  and (%(limit)s::int is null or coalesce({recall.REACH}, 0) <= %(limit)s)"
            "  and (%(start)s::timestamptz is null or e.created_at >= %(start)s)"
            "  and (%(end)s::timestamptz is null or e.created_at < %(end)s)"
            "  and (%(session)s::uuid is null or e.session_id = %(session)s)"
            # A note on marked words has two events. The one with the note has both texts.
            "  and not (e.event_type = 'PASSAGE_HIGHLIGHTED' and exists (select 1"
            "    from reader_events a where a.reader_id = e.reader_id"
            "    and a.event_type = 'ANNOTATION_CREATED'"
            "    and a.payload ->> 'highlight_id' = e.payload ->> 'highlight_id'))"
            # An earlier "what did I say about him?" is not an answer to the same question.
            "  and not (e.event_type = 'QUESTION_ASKED' and exists (select 1"
            "    from reader_events a where a.reader_id = e.reader_id"
            "    and a.event_type = 'EXPLANATION_GENERATED'"
            "    and a.payload ->> 'question_event_id' = e.event_id::text"
            "    and a.payload ->> 'prompt_version' = %(look_back)s))),"
            # Only expand inside found. An earlier version, other book or later
            # session must pass exactly the same visibility rules as the anchor.
            " anchor as (select topics from found where %(change)s and topics is not null"
            "   and (closeness >= %(close)s or lower(words) like any(%(named)s))"
            "   order by closeness desc nulls last, created_at desc, event_id limit 1),"
            " related as (select f.* from found f join anchor a on f.topics && a.topics),"
            " near as (select * from found order by closeness desc nulls last limit %(half)s)"
            " select * from near"
            " union (select * from found where event_id in (select following from near"
            "   where source_score is not null order by closeness desc limit %(saved)s))"
            " union (select * from related order by created_at, event_id limit 1)"
            " union (select * from related order by created_at desc, event_id desc limit 1)"
            " union (select * from found order by created_at desc limit %(half)s)"
            " union (select * from found order by created_at limit 1)"  # "My first question".
            # A first impression can predate the recent window and use another language.
            " union (select * from found where %(change)s and words ~* %(early)s"
            "   order by closeness desc nulls last, created_at, event_id limit %(oldest)s)"
            " union (select * from found where lower(words) like any(%(named)s)"
            "  order by (select count(*) from unnest(%(named)s::text[]) as t"
            "    where lower(words) like t) desc, created_at desc limit %(most)s)"
            # "When did I first write about him?" needs the oldest ones that name him.
            " union (select * from found where %(first)s and lower(words) like any(%(named)s)"
            "  order by created_at limit %(oldest)s)",
            {
                "reader": reader_id,
                "book": book_id,
                "before": before,
                "only_book": only_book,
                "limit": limit_seq,
                "vector": near,
                "original": original,
                "source_index": source_index,
                "half": MAX_READ // 2,
                "saved": MAX_SAVED,
                "look_back": OWN_WORDS_PROMPT,
                "named": _named(f"{asked} {query.english}"),
                "most": MAX_NAMED,
                "start": when.start,
                "end": when.end,
                "session": when.session,
                "first": when.first or change,
                "change": change,
                "early": _EARLY.pattern.replace(r"\b", r"\y"),  # PostgreSQL word boundary
                "close": recall.MIN_SIMILARITY,
                "oldest": MAX_FIRST,
            },
        )
    ).fetchall()
    # The same words said twice are shown once, as they were said last, or first when that is asked.
    last = {
        " ".join(r["words"].lower().split()): r
        for r in sorted(rows, key=lambda r: r["created_at"], reverse=when.first)
        if r["words"]
    }
    return [
        r
        for r in last.values()
        # Such a question can also have failed, or be older than the marked answers.
        if r["event_type"] != "QUESTION_ASKED" or asks_for([r["words"]], r["words"]) != "mine"
    ]


def _named(text: str) -> list[str]:
    """Patterns for the words of a question. The start of a word survives most of its endings."""
    words = re.findall(r"[^\W\d_][^\s,.?!:;“”\"()%\\]{3,}", text.lower())
    return [f"%{w[:6]}%" for w in dict.fromkeys(words) if w not in _COMMON]


_INFLECTION = re.compile(r"(?:ed|ing|s)$")
_EARLY = re.compile(
    r"\b(?:at first|first time|originally|initially|in the beginning)\b"
    r"|पहली बार|शुरू में|ಮೊದಲ ಬಾರಿ|ಮೊದಲ ಸಲ|ಆರಂಭದಲ್ಲಿ",
    re.IGNORECASE,
)


def _terms(text: str) -> set[str]:
    """Match common English endings without changing names in other scripts."""
    words = [
        _INFLECTION.sub("", w) if len(w) > 4 and w.isascii() else w
        for w in re.findall(r"\w{3,}", text.casefold())
    ]
    return set(words).union(f"{a} {b}" for a, b in pairwise(words))


async def closest(
    sarvam: SarvamClient,
    log: CallLog,
    rows: list[dict[str, Any]],
    query: SearchQuery,
    selected: set[UUID],
    first: str = "",
    *,
    asked: str = "",
) -> list[dict[str, Any]]:
    """The few that fit the question best, in order of time.

    `first` is a question for the first time. Then the oldest ones that name its thing stay too.
    """
    rows = sorted(rows, key=lambda r: r["created_at"])
    if len(rows) <= MAX_SAVED:
        return rows
    query_vectors = [v for v in (query.vector, query.english_vector) if v]
    missing = [i for i, r in enumerate(rows) if r["source_score"] is None]
    scores: dict[int, float] = {}
    if query_vectors and missing:
        texts = [
            "title: none | text: " + recall.source_text(rows[i]["words"], rows[i]["about"])
            for i in missing
        ]
        try:
            vectors = await sarvam.embed(texts, log)
        except SarvamError:
            pass  # Indexed evidence and memory vectors are still available.
        else:
            scores = {
                i: max(_cosine(v, vector) for v in query_vectors)
                for i, vector in zip(missing, vectors, strict=True)
            }

    # A rare shared name or phrase breaks ties between similar passages.
    # Count once per event, within the already authorised shortlist only.
    terms = _terms(query.english)
    matches = [terms.intersection(_terms(r["words"])) for r in rows]
    counts = Counter(w for match in matches for w in match)
    weights = {w: math.log((len(rows) + 1) / (n + 1)) for w, n in counts.items()}

    def score(i: int) -> float:
        own = scores.get(i, 0.0)
        near = 0.2 if rows[i]["passage_id"] in selected else 0.0
        exact = min(0.1, 0.01 * math.fsum(weights[w] for w in matches[i]))
        return max(own, rows[i]["closeness"] or 0.0) + exact + near

    names = [name.strip("%") for name in _named(first)]
    early = [i for i, row in enumerate(rows) if any(n in row["words"].lower() for n in names)]
    early = early[:MAX_FIRST]
    # A short follow-up often leaves the subject implicit. Share only the
    # preceding note's own score, never a boost passed through other notes.
    base = [score(i) for i in range(len(rows))]
    ranked = base.copy()
    positions = {r["event_id"]: i for i, r in enumerate(rows)}
    for i, row in enumerate(rows):
        j = positions.get(row["following"])
        if j is not None and rows[j]["created_at"] - row["created_at"] <= timedelta(minutes=15):
            ranked[j] = max(base[j], 0.6 * base[i] + 0.4 * base[j])
    order = sorted(range(len(rows)), key=lambda i: (i in early, ranked[i], i), reverse=True)
    # A general question still needs the first and last event. On a specific
    # topic these two places are more useful for evidence about that topic.
    keep: set[int] = set()
    named = _named(query.english)
    if first or len(set(named)) < 2:
        keep.update((0, len(rows) - 1))
    change = asks_change(query.english) or asks_change(asked)
    if change:
        # A dream update carries forward the evidence of the old view. An
        # explicit correction starts with its own evidence, never the old view.
        anchor = next(
            (
                i
                for i in order
                if rows[i]["topics"]
                and (
                    any(t.strip("%") in rows[i]["words"].lower() for t in named)
                    or (rows[i]["closeness"] or 0) >= recall.MIN_SIMILARITY
                )
            ),
            None,
        )
        if anchor is not None:
            topics = set(rows[anchor]["topics"])
            same = [i for i, r in enumerate(rows) if topics.intersection(r["topics"] or ())]
            keep.update((same[0], same[-1]))
    # Without a shared memory, offer the judge an earlier observation.
    # Never persist an inferred link or claim the two statements agree.
    if change or re.search(r"\band (?:what|how|why|when|where)\b", query.english, re.I):
        subject = {w for w in matches[order[0]] - _COMMON if " " not in w}
        earlier = next(
            (i for i in range(order[0]) if any(len(w) >= 4 for w in matches[i] & subject)),
            None,
        )
        if earlier is not None:
            keep.add(earlier)
        if change:
            beginnings = [i for i in order if _EARLY.search(rows[i]["words"])]
            keep.update(beginnings[:2])
            if re.search(
                r"\b(?:from the start|in the beginning)\b|शुरू में|ಆರಂಭದಲ್ಲಿ",
                f"{asked} {query.english}",
                re.I,
            ):
                keep.add(0)
    for i in order:
        if len(keep) == MAX_SAVED:
            break
        keep.add(i)
    return [rows[i] for i in sorted(keep)]


_NOW = re.compile(
    r"\b(?:now|nowadays|these days|currently|at present|at the moment)\b"
    r"|\bdo i (?:\w+ )?(?:think|feel|believe|see)\b|(?<!\w)अब(?!\w)|इस समय|ಈಗ",
    re.IGNORECASE,
)


def of_time(
    asked: str,
    chosen: list[dict[str, Any]],
    saved: list[dict[str, Any]],
    newer: dict[UUID, UUID],
) -> list[dict[str, Any]]:
    """Only the present view for "what do I think now?", and only the first one for "at first?".

    `newer` has the view that took the place of each older one. The words on the other side of the
    change come from `saved`, so they passed the same rules. A comparison keeps both sides, and so
    does a question that names no time.
    """
    if asks_change(asked) or not newer:
        return chosen
    if _EARLY.search(asked) or asks_first(asked):
        other: dict[UUID, set[UUID]] = {}
        for old, new in newer.items():
            other.setdefault(new, set()).add(old)
    elif _NOW.search(asked):
        other = {old: {new} for old, new in newer.items()}
    else:
        return chosen
    result: dict[UUID, dict[str, Any]] = {}
    for row in chosen:
        topics = row["topics"] or []
        wanted = set().union(*(other[t] for t in topics if t in other))
        left = not topics or any(t not in other for t in topics)
        # Without the words of the other side, these are the best that there are.
        for one in (not left and [r for r in saved if wanted & set(r["topics"] or ())]) or [row]:
            result[one["event_id"]] = one
    return sorted(result.values(), key=lambda r: r["created_at"])


def _cosine(a: list[float], b: list[float]) -> float:
    size = math.hypot(*a) * math.hypot(*b)
    return sum(x * y for x, y in zip(a, b, strict=True)) / size if size else 0.0


async def shown(
    conn: Connection, reader_id: UUID, answers: dict[UUID, dict[str, Any]]
) -> dict[UUID, list[dict[str, Any]]]:
    """The saved words next to each answer, by the id of the answer.

    `answers` holds the payloads. An answer keeps only the ids of the events. So words that the
    reader deleted, corrected or took back later are gone from the old answers too.
    """
    ids = {i for payload in answers.values() for i in payload.get("own_event_ids") or []}
    if not ids:
        return {}
    rows = await (
        await conn.execute(
            f"{_HISTORY.format(similarity='null::float8')} {_SAVED.format(more='')}"
            f" where {_ALLOWED} and e.event_id = any(%(ids)s::uuid[])"
            " order by e.created_at",
            {"reader": reader_id, "ids": list(ids)},
        )
    ).fetchall()
    return {
        answer: [
            {
                "memory_id": None,
                "event_id": row["event_id"],
                "kind": "own_words",
                "text": row["words"],
                "note": say(
                    row["words"], row["event_type"], payload["answer_language"], row["about"]
                ),
                # The same names as in the evidence of a memory, so the app shows both in one way.
                "type": row["event_type"],
                "about": row["about"],
                **{name: row[name] for name in ("created_at", "book_id", "book_title", "seq")},
                "chapter_title": row["chapter_title"],
            }
            for row in rows
            if str(row["event_id"]) in payload.get("own_event_ids", [])
        ]
        for answer, payload in answers.items()
    }


async def with_own_words(
    conn: Connection, reader_id: UUID, notes: Sequence[dict[str, Any]], language: str
) -> list[dict[str, Any]]:
    """Add `said`, a full sentence for the reader. A memory without such words is left out."""
    own = await load(conn, reader_id, [note["id"] for note in notes])
    return [
        note | {"said": say(row["words"], row["event_type"], language, row["about"])}
        for note in notes
        if (row := own.get(note["id"]))
    ]


async def load(conn: Connection, reader_id: UUID, ids: list[UUID]) -> dict[UUID, dict[str, Any]]:
    """The newest words of the reader behind each memory, and what they were about."""
    rows = await (
        await conn.execute(
            "select distinct on (m.id) m.id, e.event_type, coalesce(e.payload ->> 'question',"
            "  e.payload ->> 'text', e.payload ->> 'note', e.payload ->> 'value') as words,"
            " coalesce(e.payload ->> 'selection', h.quote) as about"
            " from memories m join reader_events e on e.event_id = any(m.event_ids)"
            " left join highlights h on h.id::text = e.payload ->> 'highlight_id'"
            " where m.reader_id = %s and e.reader_id = m.reader_id and m.id = any(%s)"
            " and coalesce(e.payload ->> 'question', e.payload ->> 'text',"
            "  e.payload ->> 'note', e.payload ->> 'value') is not null"
            " and e.author = 'reader' order by m.id, e.created_at desc",
            (reader_id, ids),
        )
    ).fetchall()
    return {row["id"]: row for row in rows}


async def notes_of(
    conn: Connection, reader_id: UUID, answer_id: UUID, payload: dict[str, Any]
) -> list[dict[str, Any]]:
    """What stands next to one answer: the memories behind it, and the reader's own words."""
    own = await shown(conn, reader_id, {answer_id: payload})
    notes = [*(await recall.notes_of(conn, reader_id, answer_id)), *own.get(answer_id, [])]
    await insights.attach(conn, reader_id, {answer_id: notes})
    return notes


def say(
    words: str, event_type: str, language: str, about: str | None = None, most: int = MAX_CHARS
) -> str:
    """`about` is the passage text that the reader had selected."""
    words = cut(words, most)
    kind = {"QUESTION_ASKED": "asked", "PASSAGE_HIGHLIGHTED": "marked"}.get(event_type, "noted")
    said = _FRAMES[kind][language].format(words=words)
    return f"{said} (“{cut(about, 60)}”)" if about and len(words) <= VAGUE else said


def cut(text: str, most: int) -> str:
    text = " ".join(text.split()).strip('"“” ')
    if len(text) > most:
        text = text[:most].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return text
