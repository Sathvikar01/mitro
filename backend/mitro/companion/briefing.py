"""The daily briefing: about 20 to 35 spoken seconds. Each sentence stands next to its proof.

The model writes only the scene and one open question, once for each reader and place, and
`check_brief` keeps only what the passages prove. `assembly` puts the place, a memory in the
reader's own words, the progress and the plan around it. That part is free, so it is built again
when something changes, and it still works when the model does not.
"""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb

from mitro.ai import claims, retrieval
from mitro.ai.limits import enforce_limits
from mitro.ai.prompts import BRIEF_PROMPT, brief_system_prompt
from mitro.ai.retrieval import Passage
from mitro.ai.sarvam import HOLD_SCENE, TTS_PER_CHARACTER, CallLog, SarvamClient, SarvamError
from mitro.ai.validation import (
    CitedQuote,
    InvalidAnswer,
    check_prose,
    find_citations,
    latin_names,
)
from mitro.companion.assembly import Facts, build, line_at, sentences, spoken_text
from mitro.companion.plan import get_plan, plan_left
from mitro.companion.settings import get_settings as companion_settings
from mitro.companion.settings import local_day, lock_briefings, open_book
from mitro.db import Connection, Database
from mitro.errors import ApiError, not_found
from mitro.languages import nfc, whole_words
from mitro.memory.fresh import resting
from mitro.memory.own_words import with_own_words
from mitro.memory.pick import inert
from mitro.memory.recall import LANGUAGE_MEMORY, is_wish

SCENE_CHARS = 3600
MIN_SCENE_WORDS = 25  # Less than this is only a title page. There is nothing to retell.
MAX_EACH_DAY = 6  # Scenes for one reader in one day, with every new try.
MAX_TRIES = 3  # For one place in one day.
CLAIM_SECONDS = 150  # After this, the server that was writing is gone.
WRITE_SECONDS = 100  # For all calls of one scene, so that they end before the claim does.
AUDIO_CLAIM_SECONDS = 90
WAIT_SECONDS, WAIT_STEP = 20.0, 0.5
REST_DAYS = 7  # A memory or a question that was heard does not come back sooner.


@dataclass(frozen=True, slots=True)
class CheckedBrief:
    scene: str
    quotes: list[CitedQuote]
    question: str
    names: list[str]


@dataclass(frozen=True, slots=True)
class Day:
    """What a briefing is for: one reader, one book at one place, one local day, one language."""

    reader: UUID
    book: dict[str, Any]
    date: date
    language: str
    timezone: str
    minutes: int
    pace: int  # Words in a minute.

    @property
    def place(self) -> int:
        """A jump ahead moves the place, but not what the reader has read."""
        return min(self.book["current_seq"], self.book["furthest_seq"])

    @property
    def scene_key(self) -> tuple[Any, ...]:
        return self.reader, self.book["id"], self.place, self.language, BRIEF_PROMPT


async def get_day(conn: Connection, reader_id: UUID, book_id: UUID | None) -> Day | None:
    prefs = await companion_settings(conn, reader_id)
    book = await open_book(conn, reader_id, book_id)
    if book is None:
        return None
    zone = prefs["timezone"]
    time = prefs["daily_minutes"], prefs["words_per_minute"]
    return Day(reader_id, book, local_day(zone), prefs["answer_language"], zone, *time)


async def _need_day(conn: Connection, reader_id: UUID, book_id: UUID | None) -> Day:
    if day := await get_day(conn, reader_id, book_id):
        return day
    raise ApiError(409, "nothing_to_brief", "Open a book first. Then a briefing can start.")


async def make_briefing(
    db: Database,
    sarvam: SarvamClient,
    reader_id: UUID,
    book_id: UUID | None = None,
    story: bool = False,
) -> dict[str, Any]:
    """Today's briefing. A scene is written without a question only once a day for each book.

    `story` is the reader's own wish for a scene at a new place. Then a limit is an error that
    the reader can see. Without it, the briefing is only shorter.
    """
    async with db.reader_tx(reader_id) as conn:
        day = await _need_day(conn, reader_id, book_id)
        found = await find_briefing(conn, day)
        if found and not (story and found["story"] == "available"):
            return found
        passages = await _scene(conn, day.book["id"], day.place)
        state = await _scene_state(conn, day, passages)
    if state["story"] == "available" and (story or not state["written_today"]):
        try:
            await _write_scene(db, sarvam, day, passages)
        except ApiError:
            if story:
                raise
    async with db.reader_tx(reader_id) as conn:
        # The reader can read on, delete the book or change a setting while the model writes.
        await lock_briefings(conn, reader_id)
        return await _save(conn, await _need_day(conn, reader_id, day.book["id"]))


async def facts_of(conn: Connection, day: Day) -> Facts:
    """The place, the progress and the time of the reader. No scene and no memory."""
    book = day.book
    where = await _where(conn, book["id"], book["current_seq"])
    plan = await get_plan(conn, day.reader, book["id"], day.date)
    if book["current_seq"] != day.place:
        # After a jump. The title of a chapter that is not read can tell the story.
        where = {**where, "chapter_title": f"Chapter {where['chapter']}"}
    return Facts(
        title=book["title"],
        seq=book["current_seq"],
        furthest=book["furthest_seq"],
        days_away=book["days_away"],
        **where,
        minutes=day.minutes,
        pace=day.pace,
        plan=plan,
        plan_left=await plan_left(conn, plan, book["current_seq"], day.pace) if plan else None,
    )


async def _save(conn: Connection, day: Day) -> dict[str, Any]:
    book = day.book
    passages = await _scene(conn, book["id"], day.place)
    state = await _scene_state(conn, day, passages)
    notes = await _memories(conn, day, passages)
    scene = state["content"]
    # After a jump the reader stands at another place than the last line that they read.
    here = passages and book["current_seq"] == day.place
    facts = replace(
        await facts_of(conn, day),
        scene=scene,
        ask=scene is not None and not await _was_asked(conn, day, scene["question"]),
        line=line_at(passages[-1].seq, passages[-1].content) if here else None,
        note=notes[0] if notes else None,
    )
    parts, memory_id = build(facts, day.language)
    found = await find_briefing(conn, day)
    if found and found["parts"] == parts:
        return found  # Another request was first. A new row would take its audio away.
    key = (day.reader, book["id"], day.date, book["current_seq"], day.language)
    await conn.execute(
        "delete from briefings where reader_id = %s and book_id = %s and local_date = %s"
        " and current_seq = %s and language = %s",
        key,
    )
    plain, _ = build(replace(facts, note=None), day.language)
    # The database refuses a memory that was corrected or deleted in this moment.
    for some, source in ((parts, memory_id), (plain, None)):
        saved = await conn.execute(
            "insert into briefings (reader_id, book_id, local_date, current_seq, language,"
            " furthest_seq, parts, memory_id, prompt_version)"
            " values (%s, %s, %s, %s, %s, %s, %s, %s, %s) on conflict do nothing",
            (*key, book["furthest_seq"], Jsonb(some), source, BRIEF_PROMPT if scene else None),
        )
        if saved.rowcount:
            break
    found = await find_briefing(conn, day)
    assert found is not None
    return found


async def find_briefing(conn: Connection, day: Day) -> dict[str, Any] | None:
    """Today's briefing for the present place. Another place needs another briefing."""
    book = day.book
    found = await (
        await conn.execute(
            "select f.id, f.book_id, b.title as book_title, f.language, f.current_seq,"
            " f.created_at, f.audio_seconds::float as audio_seconds, f.parts, f.memory_id"
            " from briefings f join books b on b.id = f.book_id"
            " where f.reader_id = %s and f.book_id = %s and f.local_date = %s"
            " and f.current_seq = %s and f.language = %s"
            # The progress, and what may be told, change with the furthest page.
            " and f.furthest_seq = %s and not f.stale",
            (
                day.reader, book["id"], day.date, book["current_seq"], day.language,
                book["furthest_seq"],
            ),
        )
    ).fetchone()  # fmt: skip
    if found is None:
        return None
    # A newer statement can say the opposite. The next briefing leaves the memory out.
    if (memory := found.pop("memory_id")) and await resting(conn, day.reader, [memory]):
        return None
    if any(p["kind"] == "scene" for p in found["parts"]):
        return {**found, "story": "ready"}
    passages = await _scene(conn, book["id"], day.place)
    state = await _scene_state(conn, day, passages)
    return {**found, "story": "available" if state["content"] else state["story"]}


async def is_hidden(conn: Connection, day: Day) -> bool:
    row = await conn.execute(
        "select 1 from briefing_hides where reader_id = %s and book_id = %s and local_date = %s",
        (day.reader, day.book["id"], day.date),
    )
    return await row.fetchone() is not None


async def hide_briefing(conn: Connection, reader_id: UUID, book_id: UUID, hidden: bool) -> None:
    day = await _need_day(conn, reader_id, book_id)
    key = (day.reader, day.book["id"], day.date)
    if hidden:
        await conn.execute(
            "insert into briefing_hides (reader_id, book_id, local_date) values (%s, %s, %s)"
            " on conflict do nothing",
            key,
        )
    else:
        await conn.execute(
            "delete from briefing_hides where reader_id = %s and book_id = %s and local_date = %s",
            key,
        )


# The scene: the only part that costs money ------------------------------------------------------

_KEY = "reader_id = %s and book_id = %s and place = %s and language = %s and prompt_version = %s"


async def _scene_state(conn: Connection, day: Day, passages: list[Passage]) -> dict[str, Any]:
    """The saved scene of this place, or whether one may be written now."""
    # One statement: between two of them, another request could claim the place. Then this request
    # would see the claim only in the sum, and would not wait for the scene.
    row = await (
        await conn.execute(
            "select one.*, spent.* from (select coalesce(sum(attempts), 0)::int as tries,"
            "  coalesce(bool_or(book_id = %s), false) as this_book from briefing_scenes"
            "  where reader_id = %s and (claimed_at at time zone %s)::date = %s) as spent"
            " left join (select state, content, attempts,"
            "  (claimed_at at time zone %s)::date = %s as today,"
            "  claimed_at > now() - make_interval(secs => %s) as fresh"
            f"  from briefing_scenes where {_KEY}) as one on true",
            (
                day.book["id"], day.reader, day.timezone, day.date,
                day.timezone, day.date, CLAIM_SECONDS, *day.scene_key,
            ),
        )
    ).fetchone()  # fmt: skip
    assert row is not None  # Without a scene for this place, `state` is null.
    worth = sum(len(p.content.split()) for p in passages) >= MIN_SCENE_WORDS
    busy = row["state"] == "writing" and row["fresh"]
    tired = row["today"] and row["attempts"] >= MAX_TRIES and not busy
    may = worth and row["tries"] < MAX_EACH_DAY and not tired
    if row["state"] == "ready":
        return {"content": row["content"], "story": "ready", "written_today": True}
    return {
        "content": None,
        "story": "available" if may else "none",
        # A second request at the same moment waits for the first. It does not go on without it.
        "written_today": row["this_book"] and row["state"] != "writing",
    }


async def _write_scene(
    db: Database, sarvam: SarvamClient, day: Day, passages: list[Passage]
) -> None:
    """Claim the place, then write. One request pays; another one waits for its result."""
    log = CallLog(ends_at=time.monotonic() + WRITE_SECONDS)
    claim = await _claim(db, sarvam, day, passages, log)
    if claim is None:
        return await _wait(db, day)
    content: dict[str, Any] | None = None
    try:
        checked = await _write(db, sarvam, log, day.reader, day.book, day.language, passages)
        if checked:
            by_ref = {f"P{i}": p.seq for i, p in enumerate(passages, start=1)}
            quotes = [{"seq": by_ref[q.ref], "quote": q.quote} for q in checked.quotes]
            content = {"scene": checked.scene, "quotes": quotes, "question": checked.question}
    finally:
        async with db.reader_tx(day.reader) as conn:
            await log.save(conn, day.reader)
            await conn.execute(
                f"update briefing_scenes set state = %s, content = %s where {_KEY}"
                " and state = 'writing' and claimed_at = %s",
                (
                    "ready" if content else "failed",
                    Jsonb(content) if content else None,
                    *day.scene_key,
                    claim,
                ),
            )


async def _claim(
    db: Database, sarvam: SarvamClient, day: Day, passages: list[Passage], log: CallLog
) -> datetime | None:
    async with db.reader_tx(day.reader) as conn:
        fresh = await conn.execute(
            f"select 1 from briefing_scenes where {_KEY} and (state = 'ready' or"
            " (state = 'writing' and claimed_at > now() - make_interval(secs => %s)))",
            (*day.scene_key, CLAIM_SECONDS),
        )
        if await fresh.fetchone():
            return None
        # This takes a lock for the reader, so two claims stand in a line until the commit.
        await enforce_limits(conn, day.reader, sarvam, log, HOLD_SCENE)
        if (await _scene_state(conn, day, passages))["story"] != "available":
            await log.settle(conn)
            return None  # A request before this one in the line used the last try of the day.
        row = await (
            await conn.execute(
                "insert into briefing_scenes as s (reader_id, book_id, place, language,"
                " prompt_version, claimed_at) values (%s, %s, %s, %s, %s, clock_timestamp())"
                " on conflict (reader_id, book_id, place, language, prompt_version) do update"
                " set state = 'writing', claimed_at = excluded.claimed_at, attempts = case"
                "  when (s.claimed_at at time zone %s)::date = %s then s.attempts + 1 else 1 end"
                " where s.state = 'failed' or (s.state = 'writing'"
                "  and s.claimed_at <= now() - make_interval(secs => %s))"
                " returning claimed_at",
                (*day.scene_key, day.timezone, day.date, CLAIM_SECONDS),
            )
        ).fetchone()
        if row is None:
            await log.settle(conn)
            return None
        return row["claimed_at"]


async def _wait(db: Database, day: Day) -> None:
    for _ in range(round(WAIT_SECONDS / WAIT_STEP)):
        async with db.reader_tx(day.reader) as conn:
            busy = await conn.execute(
                f"select 1 from briefing_scenes where {_KEY} and state = 'writing'",
                day.scene_key,
            )
            if await busy.fetchone() is None:
                return
        await asyncio.sleep(WAIT_STEP)


async def _was_asked(conn: Connection, day: Day, question: str) -> bool:
    """The same question on the next morning, or at the next place, is an old hook."""
    row = await conn.execute(
        "select 1 from briefings where reader_id = %s and book_id = %s"
        " and (local_date, current_seq) <> (%s, %s)"
        " and local_date > %s::date - %s and parts @> %s",
        (
            day.reader, day.book["id"], day.date, day.book["current_seq"], day.date, REST_DAYS,
            Jsonb([{"kind": "question", "text": question}]),
        ),
    )  # fmt: skip
    return await row.fetchone() is not None


async def _scene(conn: Connection, book_id: UUID, place: int) -> list[Passage]:
    """The last read passages, from the reader's place backwards, until the space is full."""
    recent = await retrieval.load(
        conn, book_id, list(range(place, max(0, place - 14), -1)), limit_seq=place
    )
    chosen: list[Passage] = []
    used = 0
    for passage in reversed(recent):
        if chosen and used + len(passage.content) > SCENE_CHARS:
            break
        used += len(passage.content)
        chosen.append(passage)
    chosen = [p for p in reversed(chosen) if p.kind != "heading"]
    return chosen


async def _where(conn: Connection, book_id: UUID, seq: int) -> dict[str, Any]:
    row = await (
        await conn.execute(
            "select c.title as chapter_title, c.ordinal as chapter,"
            " (select count(*) from chapters where book_id = %(book)s)::int as chapters,"
            " (select count(*) from passages where book_id = %(book)s)::int as passages,"
            " coalesce(sum(w.words), 0)::int as chapter_words,"
            " coalesce(sum(w.words) filter (where p.seq > %(seq)s), 0)::int as words_left"
            " from chapters c join passages p on p.chapter_id = c.id cross join lateral"
            "  (select array_length(regexp_split_to_array(trim(p.content), '\\s+'), 1) as words) w"
            " where c.book_id = %(book)s and %(seq)s between c.first_seq and c.last_seq"
            " group by c.id",
            {"book": book_id, "seq": seq},
        )
    ).fetchone()
    assert row is not None
    return row


async def _memories(conn: Connection, day: Day, passages: list[Passage]) -> list[dict[str, Any]]:
    """The reader's own thoughts about this book that are nearest to the scene. The first is used.

    One that a briefing told on another day or at another place rests for a week.
    """
    rows = await (
        await conn.execute(
            "with scene as (select extensions.avg(p.embedding) as embedding from passages p"
            "  where p.id = any(%(scene)s) and p.embedding is not null),"
            " used as (select f.memory_id from briefings f"
            "  where f.reader_id = %(reader)s and f.memory_id is not null"
            "  and f.local_date > %(day)s::date - %(rest)s"
            "  and (f.local_date, f.current_seq) <> (%(day)s, %(place)s))"
            " select m.id, m.kind, m.text from memories m, scene"
            " where m.reader_id = %(reader)s and m.status = 'active' and m.book_id = %(book)s"
            " and m.text <> all(%(language)s)"
            " and m.id not in (select memory_id from used)"
            " and not exists (select 1 from reader_events e join passages p on p.id = e.passage_id"
            "  where e.event_id = any(m.event_ids) and p.seq > %(limit)s)"
            " order by m.embedding operator(extensions.<=>) scene.embedding nulls last,"
            " m.updated_at desc limit 3",
            {
                "scene": [p.id for p in passages],
                "reader": day.reader,
                "book": day.book["id"],
                "limit": day.book["furthest_seq"],
                "day": day.date,
                "place": day.book["current_seq"],
                "rest": REST_DAYS,
                "language": list(LANGUAGE_MEMORY.values()),
            },
        )
    ).fetchall()
    rest = await resting(conn, day.reader, [row["id"] for row in rows])
    notes = [
        row
        for row in rows
        if row["id"] not in rest and not is_wish(row["kind"], row["text"], False)
    ]
    return await with_own_words(conn, day.reader, notes, day.language)


async def _write(
    db: Database,
    sarvam: SarvamClient,
    log: CallLog,
    reader_id: UUID,
    book: dict[str, Any],
    language: str,
    passages: list[Passage],
) -> CheckedBrief | None:
    messages = [
        {"role": "system", "content": brief_system_prompt(language)},
        {"role": "user", "content": passages_message(passages)},
    ]
    for _ in range(2):
        try:
            raw = await sarvam.chat(messages, log, prompt_version=BRIEF_PROMPT, max_tokens=700)
        except SarvamError:
            return None  # The place and the time are still true, so the briefing is only shorter.
        row = log.rows[-1]
        try:
            checked = check_brief(raw, passages, language)
            written = [checked.scene, checked.question]
            await refuse_unread_names(
                db, reader_id, book["id"], book["furthest_seq"], language, passages, written,
                checked.names,
            )  # fmt: skip
            sources = [p.content for p in passages]
            await claims.refuse_unproven(sarvam, log, "", " ".join(written), sources)
            return checked
        except SarvamError:
            return None  # Without its check, the scene is not shown.
        except InvalidAnswer as problem:
            row.update(status="invalid_output", error_code="invalid_brief")
            messages += [
                {"role": "assistant", "content": raw[:2500] or "(empty)"},
                {
                    "role": "user",
                    "content": f"{problem} Write the full reply again in the required layout.",
                },
            ]
    return None


def passages_message(passages: list[Passage]) -> str:
    """No note goes in here. With notes, a question once told the reader's idea as the story."""
    return "\n\n".join(
        f'<passage ref="P{i}">\n{inert(p.content)}\n</passage>'
        for i, p in enumerate(passages, start=1)
    )


_HEADING = re.compile(r"^\s*(SCENE|CITATIONS|QUESTION|NAMES):\s*(.*)$")


def sections_of(raw: str, heading: re.Pattern[str]) -> dict[str, str]:
    """The named parts of a tagged reply. Text before the first part or after END is dropped."""
    parts: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in raw.strip().splitlines():
        text = re.sub(r"(^|\s)END\s*$", "", line)
        if match := heading.match(text):
            current = parts.setdefault(match[1], [])
            current.append(match[2])
        elif current is not None:
            current.append(text)
        if text != line:
            break
    return {name: "\n".join(lines).strip() for name, lines in parts.items()}


# "My husband" from Mitro's voice sounds as if Mitro were the person in the book.
_FIRST_PERSON = re.compile(
    r"\b(?:I|[Mm](?:e|y|ine|yself))\b"
    r"|(?:^|\s)(?:मैं|मैंने|मुझे|मुझसे|मुझको|मुझमें|मेरा|मेरी|मेरे)(?=[\s,.?!।]|$)"
    r"|(?:^|\s)(?:ನನ್ನ|ನನಗ|ನಾನ)"
    rf"|{whole_words('first_person')}"
)


def check_brief(raw: str, passages: list[Passage], language: str) -> CheckedBrief:
    sections = sections_of(raw, _HEADING)
    if not {"SCENE", "CITATIONS", "QUESTION"} <= sections.keys():
        raise InvalidAnswer("The reply did not follow the required layout.")
    sources = {f"P{i}": p.content for i, p in enumerate(passages, start=1)}
    names = names_in(sections)
    scene = check_prose(sections["SCENE"], language, 420, names)
    quotes = find_citations(sections["CITATIONS"], sources)
    if not quotes:
        raise InvalidAnswer(
            "No citation matched. Copy each quote exactly, word for word, from the named passage."
        )
    question = check_prose(sections["QUESTION"], language, 200, names)
    if not question.endswith("?") or len(sentences(question)) != 1:
        raise InvalidAnswer("QUESTION must be one sentence that ends with a question mark.")
    check_retelling(scene, names, question)
    return CheckedBrief(scene, quotes, question, names)


def names_in(sections: dict[str, str]) -> list[str]:
    names = [n.strip(" .") for n in re.split(r"[,\n]", sections.get("NAMES", ""))]
    return [n for n in names if 1 < len(n) < 60]


def check_retelling(told: str, names: list[str], asked: str = "") -> None:
    """Rules for a text that tells the story again, and for the question behind it."""
    if _FIRST_PERSON.search(nfc(f"{told} {asked}")):
        raise InvalidAnswer(
            "You are not a person in the book. Do not write I, me or my in any language. Where the"
            " text says I, write the narrator; where it says my husband, the narrator's husband."
        )
    if re.search(r"[\u0900-\u0963\u0971-\u0D7F][A-Za-z]", f"{told} {asked}"):
        raise InvalidAnswer("Do not mix two scripts in one word. Use another word for it.")
    if names and not any(name in told for name in names):
        # A name in another script is often a different name: Bimala became "Bindali".
        raise InvalidAnswer("Write each name in English letters, as the passages spell it.")


async def refuse_unread_names(
    db: Database,
    reader_id: UUID,
    book_id: UUID,
    limit_seq: int,
    language: str,
    passages: list[Passage],
    written: list[str],
    names: list[str],
) -> None:
    """A name that the book uses only after `limit_seq` comes from what the model remembers."""
    if language == "en":
        names = names + [name for text in written for name in latin_names(text)]
    openers = re.findall(r"(?:^|[.!?] )([A-Z][a-z]+)", " ".join(written))
    known = " ".join(p.content for p in passages)
    async with db.reader_tx(reader_id) as conn:
        leaked = await retrieval.leaked_names(conn, book_id, limit_seq, names, known, openers)
    if leaked:
        raise InvalidAnswer(
            "The reply used a name that the passages do not contain. Use only what they say."
        )


async def speak_briefing(
    db: Database, sarvam: SarvamClient, reader_id: UUID, briefing_id: UUID
) -> bytes:
    """The audio of one saved briefing. It is made once, only when somebody asks for it, and it is
    deleted with the briefing."""
    log = CallLog()
    row = await _claim_audio(db, sarvam, reader_id, briefing_id, log)
    if row["audio"]:
        return bytes(row["audio"])
    audio: bytes | None = None
    try:
        audio = await sarvam.synthesize(spoken_text(row["parts"]), row["language"], log)
    except SarvamError:
        audio = None
    finally:
        async with db.reader_tx(reader_id) as conn:
            await log.save(conn, reader_id)
            keep = audio if audio and len(audio) < 2_000_000 else None
            kept = await conn.execute(
                "update briefings set audio = %s, audio_seconds = %s, audio_claimed_at = null"
                " where id = %s and audio_claimed_at = %s",
                (keep, mp3_seconds(keep) if keep else None, briefing_id, row["audio_claimed_at"]),
            )
    if not kept.rowcount:
        raise not_found("This briefing")  # The reader corrected its memory in this moment.
    if audio is None:
        raise _NO_AUDIO
    return audio


_NO_AUDIO = ApiError(503, "speech_unavailable", "Audio is not available now. Read the text.")


async def _claim_audio(
    db: Database, sarvam: SarvamClient, reader_id: UUID, briefing_id: UUID, log: CallLog
) -> dict[str, Any]:
    """The saved audio, or the right to make it. A second tab waits for the first, and when that
    one fails, only a new press of the button pays again."""
    waited = False
    for _ in range(round(WAIT_SECONDS / WAIT_STEP)):
        async with db.reader_tx(reader_id) as conn:
            row = await (
                await conn.execute(
                    "select audio, parts, language, audio_claimed_at, coalesce(audio_claimed_at"
                    " > now() - make_interval(secs => %s), false) as busy"
                    " from briefings where id = %s and reader_id = %s for update",
                    (AUDIO_CLAIM_SECONDS, briefing_id, reader_id),
                )
            ).fetchone()
            if row is None:
                raise not_found("This briefing")
            if row["audio"]:
                return row
            if waited and not row["busy"]:
                break
            if not row["busy"]:
                characters = sum(len(part["text"]) + 1 for part in row["parts"])
                await enforce_limits(conn, reader_id, sarvam, log, characters * TTS_PER_CHARACTER)
                claim = await (
                    await conn.execute(
                        "update briefings set audio_claimed_at = clock_timestamp() where id = %s"
                        " returning audio_claimed_at",
                        (briefing_id,),
                    )
                ).fetchone()
                assert claim is not None
                return {**row, **claim}
        waited = True
        await asyncio.sleep(WAIT_STEP)
    raise _NO_AUDIO


_KBPS_V1 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
_KBPS_V2 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
_RATE = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def mp3_seconds(data: bytes) -> float | None:
    """Count the frames of an MP3 file (layer III). None when it is not one."""
    at = 0
    if data[:3] == b"ID3" and len(data) > 10:
        size = 0
        for byte in data[6:10]:
            size = size << 7 | byte & 0x7F
        at = 10 + size
    seconds = 0.0
    while at + 4 <= len(data):
        head = data[at : at + 4]
        version, layer = head[1] >> 3 & 3, head[1] >> 1 & 3
        bitrate, rate = head[2] >> 4, head[2] >> 2 & 3
        if head[0] != 0xFF or head[1] < 0xE0 or layer != 1 or version == 1 or rate == 3:
            at += 1
            continue
        if not 0 < bitrate < 15:
            at += 1
            continue
        kbps = (_KBPS_V1 if version == 3 else _KBPS_V2)[bitrate]
        hertz = _RATE[version][rate]
        samples = 1152 if version == 3 else 576
        seconds += samples / hertz
        at += samples // 8 * kbps * 1000 // hertz + (head[2] >> 1 & 1)
    return round(seconds, 2) if seconds else None
