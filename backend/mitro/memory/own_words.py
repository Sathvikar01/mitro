"""What the reader said, in the reader's own words. No model writes or sees them here.

A sentence that a model writes about a reader can be wrong: a translation made a grandfather into a
grandmother. The saved words of the reader cannot.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from mitro.ai.prompts import OWN_WORDS_PROMPT
from mitro.ai.retrieval import SearchQuery
from mitro.ai.sarvam import CallLog, SarvamClient, SarvamError
from mitro.db import Connection
from mitro.languages import texts
from mitro.memory import recall
from mitro.memory.intent import asks_for
from mitro.memory.when import When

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

# The memories that event `e` proves or supports.
_FROM_IT = """(select b.id from memories b where b.event_ids @> array[e.event_id]
    union all select s.memory_id from memory_support s where s.event_id = e.event_id)"""
# The reader's own events that may be shown. An event stays hidden when the reader or a later
# statement took its memory back, when the reader corrected that memory, and when the reader deleted
# it. The checkpoint of an event names the memories that came from it. An older checkpoint can have
# no names. Then an accepted proposal without a memory hides every event of its run. An event that
# still has an active memory is never hidden.
_ALLOWED = f"""
  e.reader_id = %(reader)s and e.author = 'reader' and e.payload ->> 'preset' is null
  and not e.without_memory
  and (e.event_type in ('QUESTION_ASKED', 'REFLECTION_RECORDED', 'ANNOTATION_CREATED',
      'PASSAGE_HIGHLIGHTED', 'MEMORY_CORRECTED')
    or (e.event_type = 'PREFERENCE_STATED' and e.payload ->> 'preference' = 'in_own_words'))
  and not exists (select 1 from memories m join {_FROM_IT} as l on l.id = m.id
    where m.reader_id = e.reader_id
      and (m.status = 'retracted' or (m.status = 'superseded' and not exists (
        select 1 from memories s
        where s.supersedes_id = m.id and s.event_ids @> array[e.event_id]))))
  and (exists (select 1 from memories m join {_FROM_IT} as l on l.id = m.id
      where m.reader_id = e.reader_id and m.status = 'active')
    or not exists (select 1 from memory_checkpoints c where c.event_id = e.event_id
      and case when c.memory_ids is null
        then exists (select 1 from memory_proposals p
          where p.run_id = c.run_id and p.outcome = 'accepted' and p.memory_id is null)
        else exists (select 1 from unnest(c.memory_ids) as s (id)
          where not exists (select 1 from memories m where m.id = s.id)) end))"""

_SAVED = """select e.event_id, e.event_type, e.created_at, e.passage_id, p.seq,
    c.title as chapter_title, e.book_id, b.title as book_title,
    coalesce(e.payload ->> 'question', e.payload ->> 'text', e.payload ->> 'note',
      e.payload ->> 'value', e.payload ->> 'quote') as words,
    case when e.event_type <> 'PASSAGE_HIGHLIGHTED'
      then coalesce(e.payload ->> 'selection', h.quote) end as about{more}
  from reader_events e
  left join passages p on p.id = e.passage_id
  left join chapters c on c.id = p.chapter_id
  left join books b on b.id = e.book_id
  left join highlights h on h.id::text = e.payload ->> 'highlight_id'"""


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
    near = (
        "[" + ",".join(f"{x:.6f}" for x in query.english_vector) + "]"
        if (query.english_vector)
        else None
    )
    more = f""", (select max(1 - (m.embedding
        operator(extensions.<=>) %(vector)s::extensions.vector)) from memories m
      join {_FROM_IT} as l on l.id = m.id
      where m.reader_id = e.reader_id and m.status = 'active') as closeness"""
    rows = await (
        await conn.execute(
            f"with found as ({_SAVED.format(more=more)} where {_ALLOWED}"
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
            "    and a.payload ->> 'prompt_version' = %(look_back)s)))"
            " (select * from found order by closeness desc nulls last limit %(half)s)"
            " union (select * from found order by created_at desc limit %(half)s)"
            " union (select * from found order by created_at limit 1)"  # "My first question".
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
                "half": MAX_READ // 2,
                "look_back": OWN_WORDS_PROMPT,
                "named": _named(f"{asked} {query.english}"),
                "most": MAX_NAMED,
                "start": when.start,
                "end": when.end,
                "session": when.session,
                "first": when.first,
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


async def closest(
    sarvam: SarvamClient,
    log: CallLog,
    rows: list[dict[str, Any]],
    query: SearchQuery,
    selected: set[UUID],
    first: str = "",
) -> list[dict[str, Any]]:
    """The few that fit the question best, in order of time. The newest one is always there.

    `first` is a question for the first time. Then the oldest ones that name its thing stay too.
    """
    rows = sorted(rows, key=lambda r: r["created_at"])
    if len(rows) <= MAX_SAVED:
        return rows
    asked = [v for v in (query.vector, query.english_vector) if v]
    vectors: list[list[float]] = []
    if asked:
        texts = [f"title: none | text: {r['words'][:400]} {(r['about'] or '')[:200]}" for r in rows]
        try:
            vectors = await sarvam.embed(texts, log)
        except SarvamError:
            vectors = []  # The memories have their own vectors, and the newest words come first.

    def score(i: int) -> float:
        own = max((_cosine(v, vectors[i]) for v in asked), default=0.0) if vectors else 0.0
        near = 0.2 if rows[i]["passage_id"] in selected else 0.0
        return max(own, rows[i]["closeness"] or 0.0) + near + (2 if i in early else 0)

    names = [name.strip("%") for name in _named(first)]
    early = [i for i, row in enumerate(rows) if any(n in row["words"].lower() for n in names)]
    early = early[:MAX_FIRST]
    order = sorted(range(len(rows)), key=lambda i: (score(i), i), reverse=True)
    kept = [i for i in order if i not in (0, len(rows) - 1)][: MAX_SAVED - 2]
    return [rows[i] for i in sorted([0, *kept, len(rows) - 1])]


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
            f"{_SAVED.format(more='')} where {_ALLOWED} and e.event_id = any(%(ids)s::uuid[])"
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
    return [*(await recall.notes_of(conn, reader_id, answer_id)), *own.get(answer_id, [])]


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
