"""The short messages of the chat, besides the briefing. Plain code: no model and no cost.

The database says which message is due (`app.due_message`). This module writes its words, from what
is true at this moment. When nothing fits any more, it gives None, and then nothing is sent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from mitro.companion.assembly import line_at, place_and_time, spoken_title
from mitro.companion.briefing import Day, facts_of
from mitro.companion.settings import get_settings, week
from mitro.db import Connection
from mitro.languages import texts

# The words of a button, and what it opens (an address) or sends (a command).
Button = tuple[str, str]

LAST_STEP = "14"

_BUTTONS = {name: texts(f"button.{name}") for name in ("open", "start", "story", "page", "pause")}
# The number stands there once, as a fact. There is no blame, and no question why.
_AWAY = texts("away")
_LAST = texts("last")
# Only what the sessions show. A week with little reading gets the same words as a full one.
_WEEK = texts("week")
_MINUTES = texts("minutes")
_MARKED = texts("marked")

_ALMOST = texts("almost")
_ALMOST_ALL = texts("almost_all")
ALMOST_MINUTES = 10
# Marked words of a session without memory do not come back in a message.
_MAY_RETURN = """not exists (select 1 from reader_events e where e.reader_id = h.reader_id
  and e.without_memory and e.payload ->> 'highlight_id' = h.id::text)"""
SHORT_CHAPTER = 5  # Minutes. The end of such a chapter is always near. That is no news.
ALMOST_REST = 3  # Days between two such messages.
_THEN = texts("then")
_NOTE = texts("note")
HIGHLIGHT_REST = 7
NOTE_CHARS = 600
_FINISHED = texts("finished")
_NEXT = {way: texts(f"next.{way}") for way in ("open", "new")}


@dataclass(frozen=True, slots=True)
class Message:
    kind: str
    about: str | None  # Written down with the delivery, so that it does not come twice.
    text: str
    buttons: list[Button] = field(default_factory=list)
    book: UUID | None = None  # The next words of the reader are about this book.


def open_button(app_url: str, language: str, book_id: UUID) -> Button:
    return _BUTTONS["open"][language], f"{app_url}/read/{book_id}"


def story_button(language: str, book_id: UUID) -> Button:
    return _BUTTONS["story"][language], f"/recap {book_id}"


def pause_button(language: str) -> Button:
    return _BUTTONS["pause"][language], "/pause 7"


def quoted(text: str) -> str:
    """The first sentences of the words of a book or a reader, never changed."""
    text = text.strip()
    short = line_at(0, text)["quote"]
    if short != text and short[-1:] not in '.!?।"”':
        short += "…"
    # The book can bring its own marks.
    return short if short[:1] in '“"' and short[-1:] in '”"' else f"“{short}”"


async def write_message(
    conn: Connection, reader_id: UUID, day: Day | None, kind: str, about: str | None, app_url: str
) -> Message | None:
    """`day` is None for a reader without an open book."""
    if kind == "weekly":
        return await _weekly(conn, reader_id, day, app_url)
    if kind == "finished" and about:
        return await _finished(conn, reader_id, UUID(about), app_url)
    if day is None:
        return None
    if kind == "away":
        return await _away(conn, day, about, app_url)
    if kind == "briefing":  # On some days a short message says more than a briefing.
        return await _almost(conn, day, app_url) or await _old_highlight(conn, day, app_url)
    return None


async def _rests(conn: Connection, day: Day, kind: str, days: int, about: str = "") -> bool:
    """Was a message of this kind sent in the last days, or one about this at any time?"""
    found = await conn.execute(
        "select 1 from deliveries where reader_id = %s and kind = %s"
        " and status in ('sent', 'unknown') and (local_date > %s::date - %s or about = %s) limit 1",
        (day.reader, kind, day.date, days, about),
    )
    return await found.fetchone() is not None


async def _almost(conn: Connection, day: Day, app_url: str) -> Message | None:
    """The end of the chapter is near. It is told once for each chapter."""
    facts, language, book_id = await facts_of(conn, day), day.language, day.book["id"]
    left, whole = facts.words_left, facts.chapter_words
    near = 0 < left <= ALMOST_MINUTES * facts.pace and 2 * left <= whole
    near = near and whole > SHORT_CHAPTER * facts.pace
    # After a jump, the end of the chapter is near on the page, but not for the reader.
    if not near or facts.seq > facts.furthest:
        return None
    about = f"{book_id}:{facts.chapter}"
    if await _rests(conn, day, "almost", ALMOST_REST, about):
        return None
    chapter = spoken_title(facts.chapter_title)
    if language == "en" and not chapter.lower().startswith("chapter"):
        chapter = f"the chapter {chapter}"
    wording = _ALMOST_ALL if facts.chapter == facts.chapters else _ALMOST
    minutes = max(2, round(left / facts.pace))
    text = wording[language].format(minutes=minutes, chapter=chapter, title=facts.title)
    buttons = [open_button(app_url, language, book_id), story_button(language, book_id)]
    return Message("almost", about, text, buttons, book_id)


async def _old_highlight(conn: Connection, day: Day, app_url: str) -> Message | None:
    """Words that the reader marked three weeks ago or more, in this book or in a finished one. Each
    comes once. Those with a note come first: the reader had a thought there."""
    if await _rests(conn, day, "highlight", HIGHLIGHT_REST):
        return None
    marked = await (
        await conn.execute(
            "select h.id, h.quote, h.note, h.book_id, b.title, p.seq,"
            " floor(extract(epoch from now() - h.created_at) / 604800)::int as weeks"
            " from highlights h join books b on b.id = h.book_id"
            " join passages p on p.id = h.passage_id"
            " join reading_progress r on r.reader_id = h.reader_id and r.book_id = h.book_id"
            f" where h.reader_id = %s and {_MAY_RETURN} and h.created_at <= now()"
            "  - interval '21 days'"
            " and (h.book_id = %s or r.completed_at is not null)"
            " and trim(h.quote) <> '' and not exists (select 1 from deliveries d"
            "  where d.reader_id = h.reader_id and d.kind = 'highlight'"
            "  and d.about = h.id::text and d.status in ('sent', 'unknown'))"
            " order by h.note is null, h.created_at, h.id limit 1",
            (day.reader, day.book["id"]),
        )
    ).fetchone()
    if marked is None:
        return None
    language, note = day.language, (marked["note"] or "").strip()
    quote = quoted(marked["quote"])
    text = _THEN[language].format(weeks=marked["weeks"], title=marked["title"], quote=quote)
    if note:
        if len(note) > NOTE_CHARS:
            note = note[: NOTE_CHARS + 1].rsplit(maxsplit=1)[0][:NOTE_CHARS] + "…"
        text += f"\n\n{_NOTE[language].format(note=note)}"
    page = f"{app_url}/read/{marked['book_id']}?at={marked['seq']}"
    buttons = [(_BUTTONS["page"][language], page)]
    if marked["book_id"] == day.book["id"]:  # A message speaks about one book only.
        text += f"\n\n{place_and_time(await facts_of(conn, day), language)}"
        buttons.append(open_button(app_url, language, day.book["id"]))
    return Message("highlight", str(marked["id"]), text, buttons, marked["book_id"])


async def _away(conn: Connection, day: Day, step: str | None, app_url: str) -> Message | None:
    row = await (
        await conn.execute(
            "select %s::date - (max(updated_at) at time zone %s)::date as days"
            " from reading_progress where reader_id = %s",
            (day.date, day.timezone, day.reader),
        )
    ).fetchone()
    days = row["days"] if row else None
    if days is None or days < 2:
        return None  # The reader came back in the last seconds.
    place = place_and_time(await facts_of(conn, day), day.language)
    text = _AWAY[day.language].format(days=days, place=place)
    book_id = day.book["id"]
    buttons = [open_button(app_url, day.language, book_id), story_button(day.language, book_id)]
    if step == LAST_STEP:
        text += f"\n\n{_LAST[day.language]}"
    else:
        buttons.append(pause_button(day.language))
    return Message("away", step, text, buttons, book_id)


async def _weekly(
    conn: Connection, reader_id: UUID, day: Day | None, app_url: str
) -> Message | None:
    prefs = await get_settings(conn, reader_id)
    language, read = prefs["answer_language"], await week(conn, reader_id, prefs["timezone"])
    if not any(read["days"]):
        return None
    text = _WEEK[language].format(days=sum(read["days"]))
    if read["minutes"] >= 2:
        text += _MINUTES[language].format(minutes=read["minutes"])
    marked = await (
        await conn.execute(
            "select h.quote, b.title from highlights h join books b on b.id = h.book_id"
            f" where h.reader_id = %s and {_MAY_RETURN}"
            " and h.created_at > now() - interval '7 days'"
            " order by h.created_at desc limit 1",
            (reader_id,),
        )
    ).fetchone()
    parts = [text]
    if marked:
        quote = quoted(marked["quote"])
        parts.append(_MARKED[language].format(title=marked["title"], quote=quote))
    buttons: list[Button] = []
    if day:
        parts.append(place_and_time(await facts_of(conn, day), language))
        book_id = day.book["id"]
        buttons = [open_button(app_url, language, book_id), story_button(language, book_id)]
    return Message("weekly", None, "\n\n".join(parts), buttons, day.book["id"] if day else None)


async def _finished(
    conn: Connection, reader_id: UUID, book_id: UUID, app_url: str
) -> Message | None:
    """The only message that asks for the reader's own words. It names a next book, and no more."""
    language = (await get_settings(conn, reader_id))["answer_language"]
    done = await (
        await conn.execute(
            "select b.title from reading_progress r join books b on b.id = r.book_id"
            " where r.reader_id = %s and r.book_id = %s and r.completed_at is not null",
            (reader_id, book_id),
        )
    ).fetchone()
    if done is None:
        return None
    text, buttons = _FINISHED[language].format(title=done["title"]), []
    # An open book first, then an own book that is not started, then one that Mitro brings.
    following = await (
        await conn.execute(
            "select b.id, b.title, r.book_id is not null as open from books b"
            " left join reading_progress r on r.book_id = b.id and r.reader_id = %s"
            " where r.completed_at is null and b.id <> %s"
            " order by r.updated_at desc nulls last, b.owner_id is null, b.created_at desc, b.id"
            " limit 1",
            (reader_id, book_id),
        )
    ).fetchone()
    if following:
        way = "open" if following["open"] else "new"
        text += f"\n\n{_NEXT[way][language].format(title=following['title'])}"
        words, address = open_button(app_url, language, following["id"])
        buttons = [(words if following["open"] else _BUTTONS["start"][language], address)]
    buttons.append(story_button(language, book_id))
    return Message("finished", str(book_id), text, buttons, book_id)
