"""Read memories: a few for one answer, all of them for the Memory page. Nothing is written here.

Every query runs as the reader, so row level security applies. The filters on status, book and
place are fixed rules. Relevance only decides the order and what is left out.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from mitro.ai.retrieval import SearchQuery
from mitro.ai.sarvam import CallLog, SarvamClient, SarvamError
from mitro.db import Connection
from mitro.errors import not_found
from mitro.languages import LANGUAGES, NAMES, nfc, rule
from mitro.memory import insights
from mitro.memory.fresh import resting
from mitro.memory.gate import Kind, Memory
from mitro.memory.reach import REACH
from mitro.memory.wishes import ORDER, Scope, of_session
from mitro.memory.writer import MAX_PINS
from mitro.paging import PAGE, after

MAX_PREFERENCES = 3
MAX_CHARS = 900
# The closest notes, from which the answer call chooses. On the development set, 6 held the right
# note in 43 of 43 cases. With 10, the model chose more wrong notes: 4 of 46 questions, not 1.
MAX_CANDIDATES = 6
MAX_TARGETS = 30  # The memories that one run of `dream.py` shows to the model.
MAX_FOUND = 50  # Rows of each search of the database, for preferences and for other memories.
# Below this cosine a note is not a candidate. The limit cannot choose a note. It only removes the
# far ones: on two development sets it kept 87 of 91 useful notes and removed 348 of 1057 notes,
# with no large difference between the languages (docs/phase-6-1-1-report.md).
MIN_SIMILARITY = 0.63

LANGUAGE_MEMORY = {code: f"Chose answers in {spec.name}." for code, spec in LANGUAGES.items()}

_PINNED = "exists (select 1 from memory_pins i where i.memory_id = m.id) as pinned"
_STATED = """(m.kind = 'preference' or m.typed or exists (select 1 from reader_events e
  where e.event_id = any(m.event_ids) and e.event_type = 'MEMORY_CORRECTED')) as stated,
  (select max(e.created_at) from reader_events e
  where e.event_id = any(m.event_ids) and e.event_type = 'MEMORY_CORRECTED') as corrected_at,
  greatest((select max(e.created_at) from memory_support s join reader_events e
      on e.event_id = s.event_id where s.memory_id = m.id),
    -- Another remark can stand in the evidence. The words that closed the older version count.
    coalesce((select p.closed_said_at from memories p
        where p.id = m.supersedes_id and p.closed_by = 'run'),
      (select max(e.created_at) from reader_events e where e.reader_id = m.reader_id
        and e.event_id = any(m.event_ids)))) as said_at,
  m.closed_by, m.closed_said_at"""


@dataclass(frozen=True, slots=True)
class Recalled:
    id: UUID
    kind: Kind
    text: str
    wish: bool = False  # About the form of the answers, so it applies to each of them.
    said: str | None = None  # The reader's own words, ready to be shown.
    words: str = ""  # The same words without a frame, and the words of the book they are about.
    about: str | None = None
    scope: Scope = "all"  # Where a wish counts.
    pin: int | None = None  # Its place among the pinned wishes.


# "Explain with an example" shapes every answer. "The Mouse is my favourite" is a taste: it belongs
# only to a question about the Mouse, like every other memory.
_HINDI, _ENGLISH = "(?:हिंदी|हिन्दी)", "(?:अंग्रेज़ी|अंग्रेजी|इंग्लिश)"
_WISH = re.compile(
    r"\b(?:answer|expla\w+|example|sentence|spoil\w*|bullet|summar\w+|translat\w+|meaning|simple"
    r"|simply|short|shorter|brief|briefly|detail\w*|compar\w+)s?\b"
    r"|(?:^\W*|[.!?,;:]\s*|\b(?:please|pls|kindly|to|and|or|then|also|always|never|not|don'?t|can"
    r"|could|would|you|just|only|first) )(?:tell|show|give|teach|remind|ask) me\b"
    # The name of a language alone is no wish: "my school was English".
    r"|\b(?:in|into|to|use|using|prefers?|want|speak|write)"
    rf" (?:(?:simple|plain|easy|only) )*(?:{NAMES})\b"
    rf"|\b(?:{NAMES})(?: only)?,? (?:please|pls)\b|^\W*(?:{NAMES})\W*$"
    r"|ಉತ್ತರ|ವಿವರ|ಉದಾಹರಣೆ|ಅರ್ಥ|(?:ಕನ್ನಡ|ಇಂಗ್ಲಿಷ್|ಇಂಗ್ಲಿಷ)(?:ದ|ನ)?ಲ್ಲಿ|ಸರಳ|ಚಿಕ್ಕ|ಸಂಕ್ಷಿಪ್ತ|ಹೇಳಿ|ಹೇಳು"
    rf"|जवाब|उत्तर|समझा|उदाहरण|मतलब|अर्थ|(?:{_HINDI}|{_ENGLISH}) (?:में|मे)|सरल|आसान|छोटे|छोटा"
    r"|संक्षेप|बताइ|बताओ|बताएँ|बताया कर",
    re.IGNORECASE,
)
# "I like short stories in English" is about books. These parts go before the test above.
_FORM = (
    rf"(?:{NAMES}|short\w*|simple|brief|detailed|long|translated|bilingual|(?:in|into) (?:{NAMES}))"
)
_WORK = (
    r"(?:books?|novels?|novellas?|stor(?:y|ies)|tales?|poe(?:ms?|try)|plays?|fiction|literature|prose"
    r"|writers?|authors?|poets?|writing|classics?|films?|movies|songs?|chapters?|characters?"
    r"|descriptions?|dialogues?|scenes?|translations?|editions?)"
)
_WORK_KN = r"(?:ಕಾದಂಬರಿ|ಪುಸ್ತಕ|ಕಥೆ|ಕತೆ|ಕವಿತೆ|ಕವನ|ಕಾವ್ಯ|ಸಾಹಿತ್ಯ|ನಾಟಕ|ಲೇಖಕ|ಬರಹ|ಅಧ್ಯಾಯ)\S*"
_WORK_HI = r"(?:उपन्यास|किताब|क़िताब|पुस्तक|कहानि|कहानी|कथा|कविता|काव्य|साहित्य|नाटक|लेखक|लेखन|अध्याय)\S*"
_FORM_KN, _FORM_HI = "(?:ಕನ್ನಡ|ಇಂಗ್ಲಿಷ|ಸರಳ|ಚಿಕ್ಕ|ಸಣ್ಣ|ಸಂಕ್ಷಿಪ್ತ)", "(?:हिंदी|हिन्दी|अंग्रे|सरल|आसान|छोटे|छोटी)"
_ABOUT_BOOKS = re.compile(
    rf"\b{_FORM}(?: (?!answer|expla|summar|meaning|sentence|example)[\w'-]+){{0,2}} {_WORK}\b"
    rf"(?: in (?:{NAMES})\b)?"
    rf"|\b{_WORK}(?: (?!answer|expla|summar|please)[\w'-]+){{0,2}} in (?:{NAMES})\b"
    rf"|\b{_WORK} (?:that|which|who|with|where|whose)\b[^.!?;]*"
    rf"|{_FORM_KN}\S*(?:\s+\S+)??\s+{_WORK_KN}|{_FORM_HI}\S*(?:\s+\S+){{0,2}}?\s+{_WORK_HI}",
    re.IGNORECASE,
)


def is_wish(kind: str, text: str, typed: bool) -> bool:
    """`typed` means that the reader wrote it, or an older version, in the field for wishes."""
    asks = _WISH.search(_ABOUT_BOOKS.sub("books", nfc(text)))
    return kind == "preference" and (typed or bool(asks))


_NO_EXAMPLE = re.compile(
    r"\b(?:no|not|never|without|stop|skip)\b[^.!?;]{0,30}\b(?:example|compar)"
    r"|n['’]t\b[^.!?;]{0,30}\b(?:example|compar)"
    r"|ಉದಾಹರಣೆ\S*\s+(?:ಬೇಡ|ಬೇಕಿಲ್ಲ|ಇಲ್ಲದೆ|ಕೊಡಬೇಡ)|ಉದಾಹರಣೆಯಿಲ್ಲದೆ"
    r"|बिना उदाहरण|उदाहरण\S*\s+(?:के बिना|मत|नहीं|न)(?!\S)",
    re.IGNORECASE,
)


def asks_for_example(text: str) -> bool | None:
    """None: the words say nothing about examples."""
    signs = rf"example|compar|ಉದಾಹರಣೆ|ಹೋಲಿ|उदाहरण|तुलना|{rule('example')}"
    if not re.search(signs, nfc(text), re.IGNORECASE):
        return None
    return not _NO_EXAMPLE.search(nfc(text))


def source_text(words: str, about: str | None) -> str:
    """Use the same representation during consolidation and live recall."""
    return f"{words[:400]} {(about or '')[:200]}"


async def embed_texts(sarvam: SarvamClient, log: CallLog, texts: list[str]) -> list[str | None]:
    """Vectors for memory texts. Without them, a memory is still found by its words."""
    if not any(texts):
        return [None] * len(texts)
    try:
        vectors = await sarvam.embed([f"title: none | text: {t or '-'}" for t in texts], log)
    except SarvamError:
        return [None] * len(texts)
    return [as_vector(v) if t else None for t, v in zip(texts, vectors, strict=True)]


def as_vector(values: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in values) + "]"


# The active memories that new events of this book can change, without those that have evidence from
# a page after the furthest place.
_OPEN = """
  from memories m where m.reader_id = %(reader)s and m.status = 'active'
    and (m.book_id is null or m.book_id = %(book)s) and m.text <> all(%(language)s)
    and not exists (
      select 1 from reader_events e join passages p on p.id = e.passage_id
      join reading_progress r on r.reader_id = m.reader_id and r.book_id = p.book_id
      where e.event_id = any(m.event_ids) and p.book_id = %(book)s
        and p.seq > r.furthest_seq and r.completed_at is null)"""


async def open_memories(
    conn: Connection,
    reader_id: UUID,
    book_id: UUID | None,
    about: Sequence[tuple[str, str | None]] = (),
    limit: int = MAX_TARGETS,
) -> list[Memory]:
    """The memories that new events of this book can change: at most `limit`, newest first.

    `about` has the words of each event with their vector. Half of the places are for the memories
    that are closest to one of them, by the vector or by rare words that both have. The others are
    the newest ones.
    """
    rows = await (
        await conn.execute(
            f"""
            with open as materialized (
              select m.id, m.embedding, m.updated_at,
                tsvector_to_array(to_tsvector('english', m.text)) as words {_OPEN}
            ), event as materialized (
              select a.n, a.vector::extensions.vector as vector,
                tsvector_to_array(to_tsvector('english', a.text)) as words
              from unnest(%(texts)s::text[], %(vectors)s::text[]) with ordinality a(text, vector, n)
            ), word as (
              select o.id, w.word, count(*) over (partition by w.word) as uses
              from open o cross join lateral unnest(o.words) w(word)
            ), by_words as (
              select w.id, row_number() over (partition by e.n
                order by sum(1.0 / w.uses) desc, max(o.updated_at) desc) as place
              from event e join word w on w.word = any(e.words) join open o on o.id = w.id
              group by e.n, w.id
            ), by_vector as (
              select o.id, row_number() over (partition by e.n
                order by o.embedding operator(extensions.<=>) e.vector, o.updated_at desc) as place
              from event e join open o on o.embedding is not null and e.vector is not null
            ), topic as (
              select id from (select * from by_words union all select * from by_vector) f
              group by id order by min(place), count(*) desc, id limit %(topic)s
            ), chosen as (
              select o.id from open o left join topic t on t.id = o.id
              order by t.id is null, o.updated_at desc limit %(limit)s
            )
            select m.id, m.kind, m.text, m.status, m.event_ids, m.updated_at, m.book_id, {_PINNED},
              {_STATED}
            from memories m join chosen c on c.id = m.id order by m.updated_at desc
            """,
            {
                "reader": reader_id,
                "book": book_id,
                "language": list(LANGUAGE_MEMORY.values()),
                "texts": [text for text, _ in about],
                "vectors": [vector for _, vector in about],
                "topic": limit // 2,
                "limit": limit,
            },
        )
    ).fetchall()
    return [Memory(**row) for row in rows]


async def has_more_open(conn: Connection, reader_id: UUID, book_id: UUID | None) -> bool:
    """There are more open memories than one prompt can hold, so the topic must choose."""
    row = await (
        await conn.execute(
            f"select count(*) > %(limit)s as more {_OPEN}",
            {
                "reader": reader_id,
                "book": book_id,
                "language": list(LANGUAGE_MEMORY.values()),
                "limit": MAX_TARGETS,
            },
        )
    ).fetchone()
    return bool(row and row["more"])


async def nearest(
    conn: Connection, reader_id: UUID, book_id: UUID | None, text: str, vector: str | None
) -> list[Memory]:
    """The memories closest to a text, with every status, also the closed ones.

    Only those of this book and those without a book: the same thought about another book is a
    memory of its own, with its own evidence.
    """
    rows = await (
        await conn.execute(
            "select m.id, m.kind, m.text, m.status, m.event_ids, m.updated_at, m.book_id,"
            f" {_PINNED}, {_STATED},"
            " 1 - (m.embedding operator(extensions.<=>) %(vector)s::extensions.vector)"
            "   as similarity"
            " from memories m where m.reader_id = %(reader)s"
            " and (m.book_id is null or m.book_id = %(book)s)"
            " order by (lower(m.text) = lower(%(text)s)) desc, similarity desc nulls last"
            " limit 40",
            {"reader": reader_id, "book": book_id, "text": text, "vector": vector},
        )
    ).fetchall()
    return [Memory(**row) for row in rows]


async def has_any(
    conn: Connection, reader_id: UUID, book_id: UUID, session_id: UUID | None = None
) -> bool:
    row = await (
        await conn.execute(
            "select exists (select 1 from memories where reader_id = %s and status = 'active'"
            " and (book_id is null or book_id = %s) and text <> all(%s)) as found",
            (reader_id, book_id, list(LANGUAGE_MEMORY.values())),
        )
    ).fetchone()
    return bool(row and row["found"]) or bool(await of_session(conn, reader_id, session_id))


async def recall(
    conn: Connection,
    reader_id: UUID,
    book_id: UUID,
    limit_seq: int,
    query: SearchQuery,
    only_here: bool = False,
    session_id: UUID | None = None,
) -> list[Recalled]:
    """The wishes of the reader, then the candidates that are closest to this question.

    Wishes about the answers apply to every answer: first those for this session, then those for
    this book, then those for every book. A candidate must be about this book and must not come from
    a page after the reader's place. Closeness does not mean that a candidate belongs to the
    question: the answer call and `memory/pick.py` decide that. A question about the reader's own
    earlier words does not come here (`memory/own_words.py`).

    `only_here` means that the reader chose a limit before their furthest place. Then a memory of
    words that they said after they had read on stays out too. A wish is not about the story.

    An older view gives its place to what the reader thinks now, and of the same thought only the
    last one counts (`_present`).
    """
    rows = await (
        await conn.execute(
            f"""
            with eligible as (
              select m.id, m.kind, m.text, m.typed, m.updated_at, m.book_id,
                (select i.place from memory_pins i where i.memory_id = m.id) as pin,
                m.embedding is null as bare,
                w.shared, later.it as later,
                1 - (m.embedding operator(extensions.<=>) %(vector)s::extensions.vector)
                  as similarity
              from memories m cross join lateral (
                select cardinality(array(
                  select unnest(tsvector_to_array(to_tsvector('english', m.text)))
                  intersect
                  select unnest(tsvector_to_array(to_tsvector('english', %(english)s)))
                )) as shared) w
              cross join lateral (select %(only_here)s and exists (
                select 1 from reader_events e left join passages p on p.id = e.passage_id
                where e.event_id = any(m.event_ids) and {REACH} > %(limit)s) as it) later
              where m.reader_id = %(reader)s and m.status = 'active'
                and (m.book_id is null or m.book_id = %(book)s)
                and m.text <> all(%(language)s)
                and not exists (
                  select 1 from reader_events e join passages p on p.id = e.passage_id
                  where e.event_id = any(m.event_ids) and p.book_id = %(book)s
                    and p.seq > %(limit)s)
                and (m.kind = 'preference' or not later.it)
            ), ranked as (
              select e.*, row_number() over (partition by e.kind = 'preference'
                  order by e.similarity desc nulls last, e.shared desc, e.updated_at desc) as place,
                row_number() over (partition by e.bare, e.kind = 'preference'
                  order by e.shared desc, e.updated_at desc) as place_by_words
              from eligible e
            )
            select id, kind, text, typed, book_id, pin, bare, shared, similarity, later from ranked
            -- Two searches: the closest ones, and the ones without a vector that share most words.
            where place <= %(most)s or (bare and place_by_words <= %(most)s) or pin is not null
            order by similarity desc nulls last, shared desc, updated_at desc
            """,
            {
                "reader": reader_id,
                "book": book_id,
                "limit": limit_seq,
                "only_here": only_here,
                "english": query.english,
                "vector": as_vector(query.vector) if query.vector else None,
                "language": list(LANGUAGE_MEMORY.values()),
                "most": MAX_FOUND,
            },
        )
    ).fetchall()
    rows = await _present(conn, reader_id, book_id, limit_seq, only_here, rows)
    rest = await resting(conn, reader_id, [r["id"] for r in rows if r["pin"] is None])
    rows = [
        r
        for r in rows
        if r["id"] not in rest and (not r["later"] or is_wish(r["kind"], r["text"], r["typed"]))
    ]
    found = [
        Recalled(
            r["id"],
            r["kind"],
            r["text"],
            r["pin"] is not None or is_wish(r["kind"], r["text"], r["typed"]),
            scope="book" if r["book_id"] else "all",
            pin=r["pin"],
        )
        for r in rows
    ]
    now = [
        Recalled(w["event_id"], "preference", w["text"], True, scope="session")
        for w in await of_session(conn, reader_id, session_id)
    ]
    wishes: list[Recalled] = []
    in_order = sorted(
        [*now, *(m for m in found if m.wish and m.pin is None)],
        key=lambda wish: ORDER.index(wish.scope),
    )
    for wish in in_order[:MAX_PREFERENCES]:
        if sum(len(m.text) for m in [*wishes, wish]) <= MAX_CHARS:
            wishes.append(wish)
    # The pinned ones have a space of their own, so no other wish can take their place.
    wishes += [m for m in found if m.pin is not None]
    wishes.sort(key=lambda wish: (ORDER.index(wish.scope), wish.pin or MAX_PINS + 1))
    # Without a vector, on either side, the similarity is not known and the note stays.
    far = {
        r["id"] for r in rows if r["similarity"] is not None and r["similarity"] < MIN_SIMILARITY
    }
    closest = [m for m in found if not m.wish and m.id not in far][:MAX_CANDIDATES]
    # A correction that was saved without a vector is found by its words.
    worded = {r["id"] for r in rows if r["bare"] and r["shared"] >= 2}
    late = [m for m in found if m.id in worded and not m.wish and m not in closest][:1]
    return [*wishes, *closest[: MAX_CANDIDATES - len(late)], *late]


async def _present(
    conn: Connection,
    reader_id: UUID,
    book_id: UUID,
    limit_seq: int,
    only_here: bool,
    rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """The rows with the newer view in the place of each older one.

    A question in old words is close to the old view only. So the newer one also takes its place in
    the order. A view about another book never comes into an answer about this one.
    """
    newer = await insights.newer(conn, reader_id, book_id, limit_seq, only_here)
    wanted = [newer[row["id"]] for row in rows if row["id"] in newer]
    if not wanted:
        return rows
    found = await (
        await conn.execute(
            "select id, kind, text, typed, book_id from memories where reader_id = %s"
            " and id = any(%s) and (book_id is null or book_id = %s)",
            (reader_id, wanted, book_id),
        )
    ).fetchall()
    now = {row["id"]: row for row in found}
    kept: dict[UUID, dict[str, Any]] = {}
    for row in rows:
        row = {**row, **now.get(newer.get(row["id"]), {})}
        kept.setdefault(row["id"], row)
    return list(kept.values())


async def notes_of(conn: Connection, reader_id: UUID, explanation_id: UUID) -> list[dict[str, Any]]:
    """The memories behind one answer. A memory that was corrected or taken back is not shown."""
    return await (
        await conn.execute(
            "select m.id as memory_id, m.kind, m.text, n.note from memory_notes n"
            " join memories m on m.id = n.memory_id"
            " where n.explanation_event_id = %s and n.reader_id = %s and m.status = 'active'"
            " order by n.note is null, m.kind, m.id",
            (explanation_id, reader_id),
        )
    ).fetchall()


async def books_with_pages(conn: Connection, reader_id: UUID) -> list[dict[str, Any]]:
    """The books that the journal has a page about, with what tells two editions apart."""
    return await (
        await conn.execute(
            "select b.id, b.title, b.author, b.edition_label, b.created_at from books b"
            " where exists (select 1 from memories m where m.book_id = b.id and m.reader_id = %s"
            "  and m.status = 'active' and m.kind <> 'preference')"
            " order by lower(b.title), b.created_at, b.id",
            (reader_id,),
        )
    ).fetchall()


# "pages" is the journal, "wishes" the preferences, and "closed" what answers do not use any more.
Part = Literal["pages", "wishes", "closed"]


# What the reader wrote in an event, and the words of the book that it is about.
_WRITTEN = """case when e.payload ->> 'preference' = 'answer_language' then null
  else coalesce(e.payload ->> 'question', e.payload ->> 'text',
    e.payload ->> 'note', e.payload ->> 'value') end"""
_ABOUT = "coalesce(e.payload ->> 'selection', h.quote, e.payload ->> 'quote')"
_REACH_HERE = REACH.replace("%(book)s", "%(here)s::uuid")
# Words that support a memory can be newer than it, and the limit of the reader counts for them too.
_NOT_LATER = f"(%(up_to)s::int is null or coalesce({_REACH_HERE}, 0) <= %(up_to)s)"


async def list_memories(
    conn: Connection,
    reader_id: UUID,
    *,
    part: Part | None = None,
    book_id: UUID | None = None,
    words: str = "",
    kind: Kind | None = None,
    in_use: bool | None = None,
    memory_ids: list[UUID] | None = None,
    here: UUID | None = None,
    up_to_seq: int | None = None,
    before: str | None = None,
    limit: int = PAGE,
) -> list[dict[str, Any]]:
    """One page of the memories with the events that prove or support them, newest first.

    `before` is the `updated_at` and the `id` of the last memory of the page before this one.
    Each of the `words` stands in the memory, in the words behind it, or in the words of the book.
    `up_to_seq` is a limit of the reader in the book `here`. What they said later is not there.
    """
    at, last = after(before)
    return await (
        await conn.execute(
            f"""
            select m.id, m.kind, m.text, m.status, m.book_id, b.title as book_title,
              m.supersedes_id, m.created_at, m.updated_at,
              -- After "Stop using" the pin waits, so "Undo" brings the wish back to its place.
              case when m.status = 'active' then (select i.place from memory_pins i
                where i.memory_id = m.id) end as pin,
              -- The exact words of a note or a reflection, because the reader wanted that.
              m.typed and m.kind <> 'preference' as saved,
              m.kind = 'preference' and m.book_id is not null and exists (select 1 from memories n
                where n.supersedes_id = m.id and n.book_id is null) as wider,
              -- The reader corrected it. A newer version keeps the older evidence, so an earlier
              -- correction does not count.
              m.status = 'superseded' and exists (select 1 from memories n
                join reader_events e on e.event_id = any(n.event_ids)
                where n.supersedes_id = m.id and e.event_type = 'MEMORY_CORRECTED'
                  and e.event_id <> all(m.event_ids)) as corrected,
              (select coalesce(jsonb_agg(jsonb_build_object(
                  'event_id', e.event_id, 'type', e.event_type, 'created_at', e.created_at,
                  'words', {_WRITTEN}, 'about', {_ABOUT},
                  'book_id', e.book_id, 'book_title', eb.title, 'seq', p.seq,
                  'chapter_title', c.title) order by e.created_at), '[]'::jsonb)
                from reader_events e
                left join books eb on eb.id = e.book_id
                left join passages p on p.id = e.passage_id
                left join chapters c on c.id = p.chapter_id
                left join highlights h on h.id::text = e.payload ->> 'highlight_id'
                where (e.event_id = any(m.event_ids) or e.event_id in (
                  select s.event_id from memory_support s where s.memory_id = m.id))
                  and {_NOT_LATER}) as evidence
            from memories m left join books b on b.id = m.book_id
            where m.reader_id = %(reader)s
              and (%(ids)s::uuid[] is null or m.id = any(%(ids)s))
              and (%(book)s::uuid is null or m.book_id = %(book)s)
              and (%(part)s::text is null or %(part)s = case when m.status <> 'active' then 'closed'
                when m.kind = 'preference' then 'wishes' else 'pages' end)
              and (%(kind)s::text is null or m.kind = %(kind)s)
              and (%(in_use)s::boolean is null or (m.status = 'active') = %(in_use)s)
              and (%(up_to)s::int is null or not exists (select 1 from reader_events e
                left join passages p on p.id = e.passage_id
                where e.event_id = any(m.event_ids) and {_REACH_HERE} > %(up_to)s))
              and (%(at)s::timestamptz is null or (m.updated_at, m.id) < (%(at)s, %(last)s::uuid))
              and (%(words)s::text[] = '{{}}' or m.id in (
                select kept.id from (
                  select k.id, lower(normalize(concat_ws(' ', k.text,
                    string_agg(concat_ws(' ', {_WRITTEN}, {_ABOUT}), ' ')))) as words
                  from memories k cross join lateral (select unnest(k.event_ids)
                    union all select s.event_id from memory_support s where s.memory_id = k.id
                  ) as source (event_id)
                  join reader_events e on e.event_id = source.event_id
                  left join passages p on p.id = e.passage_id
                  left join highlights h on h.id::text = e.payload ->> 'highlight_id'
                  where k.reader_id = %(reader)s and e.reader_id = %(reader)s and {_NOT_LATER}
                  group by k.id) as kept
                where not exists (select 1 from unnest(%(words)s::text[]) as word
                  where strpos(kept.words, word) = 0)))
            order by m.updated_at desc, m.id desc limit %(limit)s
            """,
            {
                "reader": reader_id,
                "ids": memory_ids,
                "book": book_id,
                "words": nfc(words.lower()).split(),
                "kind": kind,
                "in_use": in_use,
                "part": part,
                "here": here,
                "up_to": up_to_seq,
                "at": at,
                "last": last,
                "limit": limit,
            },
        )
    ).fetchall()


async def versions_of(
    conn: Connection,
    reader_id: UUID,
    memory_id: UUID,
    here: UUID | None = None,
    up_to_seq: int | None = None,
) -> list[dict[str, Any]]:
    """How one entry changed, oldest version first, with the words that made each version.

    `processed_at` is when Mitro read the words. The date of the words themselves is in `words`.
    When the next version is a correction, the sentence of this one was a mistake of Mitro. So it
    is not given: the reader never thought that. A version from after the limit leaves no trace.
    """
    rows = await (
        await conn.execute(
            f"""
            with recursive older as (
              select id, supersedes_id, 0 as place from memories
              where id = %(id)s and reader_id = %(reader)s
              union all
              select m.id, m.supersedes_id, o.place - 1 from memories m
              join older o on m.id = o.supersedes_id where m.reader_id = %(reader)s
            ), newer as (
              select id, 0 as place from memories where id = %(id)s and reader_id = %(reader)s
              union all
              select m.id, n.place + 1 from memories m
              join newer n on m.supersedes_id = n.id where m.reader_id = %(reader)s
            )
            select m.id, m.status, m.text, m.typed and m.kind <> 'preference' as saved,
              m.created_at as processed_at, m.updated_at,
              m.kind = 'preference' and m.book_id is null and b.book_id is not null as wider,
              (select coalesce(jsonb_agg(jsonb_build_object(
                  'event_id', e.event_id, 'type', e.event_type, 'created_at', e.created_at,
                  'words', {_WRITTEN}, 'about', {_ABOUT},
                  'book_id', e.book_id, 'book_title', eb.title, 'seq', p.seq,
                  'chapter_title', c.title) order by e.created_at), '[]'::jsonb)
                from reader_events e
                left join books eb on eb.id = e.book_id
                left join passages p on p.id = e.passage_id
                left join chapters c on c.id = p.chapter_id
                left join highlights h on h.id::text = e.payload ->> 'highlight_id'
                -- A version keeps the evidence of the one before it. Only the new words count here,
                -- but words that the reader kept are the same words as before.
                where e.event_id = any(m.event_ids) and (b.id is null
                  or m.typed and m.kind <> 'preference' or e.event_id <> all(
                  b.event_ids || array(select s.event_id from memory_support s
                    where s.memory_id = b.id)))) as words,
              %(up_to)s::int is not null and exists (select 1 from reader_events e
                left join passages p on p.id = e.passage_id
                where e.event_id = any(m.event_ids) and {_REACH_HERE} > %(up_to)s) as later
            from (select id, place from older union select id, place from newer) as line
            join memories m on m.id = line.id left join memories b on b.id = m.supersedes_id
            order by line.place
            """,
            {"reader": reader_id, "id": memory_id, "here": here, "up_to": up_to_seq},
        )
    ).fetchall()
    if not rows:
        raise not_found("This memory")
    result = []
    for i, row in enumerate(rows):
        after_it = rows[i + 1] if i + 1 < len(rows) else None
        corrected = after_it is not None and _is_correction(after_it)
        # Then the words of the reader say it, and not a sentence of Mitro.
        own = _is_correction(row) or row["saved"]
        if row["later"]:
            continue
        change = "kept" if row["saved"] else "corrected" if _is_correction(row) else "changed"
        if row["wider"]:
            change = "wider"
        mistaken = corrected and not own
        result.append(
            {
                "id": row["id"],
                "status": row["status"],
                "change": change if result else "first",
                "words": row["words"],
                "understood": None if own or mistaken else row["text"],
                # A hidden correction must not show itself here.
                "mistaken": mistaken and after_it is not None and not after_it["later"],
                "processed_at": row["processed_at"],
                "closed_at": row["updated_at"] if row["status"] == "retracted" else None,
            }
        )
    return result


def _is_correction(version: dict[str, Any]) -> bool:
    return any(e["type"] == "MEMORY_CORRECTED" for e in version["words"])


async def one_memory(conn: Connection, reader_id: UUID, memory_id: UUID) -> dict[str, Any]:
    """A memory from a link. It can be older than the first page of the list, or closed."""
    found = await list_memories(conn, reader_id, memory_ids=[memory_id])
    if not found:
        raise not_found("This memory")
    return found[0]
