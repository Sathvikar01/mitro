"""The daily briefing: 20 to 35 spoken seconds. Each sentence stands next to what proves it.

Plain code writes the place and the time. The model writes the scene, one reminder and one open
question, and `check_brief` keeps only what the passages or a memory of the reader prove.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb

from serene_reads.ai import retrieval
from serene_reads.ai.answers import enforce_limits
from serene_reads.ai.prompts import BRIEF_PROMPT, brief_system_prompt
from serene_reads.ai.retrieval import Passage
from serene_reads.ai.sarvam import CallLog, SarvamClient, SarvamError
from serene_reads.ai.validation import (
    CitedQuote,
    InvalidAnswer,
    check_prose,
    find_citations,
    latin_names,
)
from serene_reads.companion.plan import WORDS_PER_MINUTE
from serene_reads.companion.settings import get_settings as companion_settings
from serene_reads.companion.settings import local_day, open_book
from serene_reads.db import Connection, Database
from serene_reads.errors import ApiError, not_found
from serene_reads.memory.own_words import with_own_words
from serene_reads.memory.pick import inert
from serene_reads.memory.recall import LANGUAGE_MEMORY, is_wish

SCENE_CHARS = 3600
MAX_EACH_DAY = 6  # Reading on makes the briefing old. After this many, a short one without a model.
# Bulbul speaks about this many characters in a second. scripts/companion_eval.py measures it.
CHARS_PER_SECOND = {"en": 12.9, "kn": 12.9, "hi": 14.0}
MAX_SECONDS = 34.0
_SCENE_SIZE = {"en": "25 to 40 words", "kn": "15 to 26 words", "hi": "24 to 38 words"}

_PLACE = {
    "en": "You stopped in {title}, in the chapter {chapter}.",
    "kn": "ನೀವು {title} ಪುಸ್ತಕದಲ್ಲಿ, {chapter} ಅಧ್ಯಾಯದಲ್ಲಿ ನಿಲ್ಲಿಸಿದ್ದೀರಿ.",
    "hi": "आप {title} में, {chapter} अध्याय पर रुके थे।",
}
_MINUTES = {
    "en": "About {m} minutes will take you to the end of this chapter.",
    "kn": "ಸುಮಾರು {m} ನಿಮಿಷದಲ್ಲಿ ಈ ಅಧ್ಯಾಯ ಮುಗಿಯುತ್ತದೆ.",
    "hi": "लगभग {m} मिनट में यह अध्याय पूरा हो जाएगा।",
}


@dataclass(frozen=True, slots=True)
class CheckedBrief:
    scene: str
    quotes: list[CitedQuote]
    question: str
    names: list[str]


async def make_briefing(db: Database, sarvam: SarvamClient, reader_id: UUID) -> dict[str, Any]:
    async with db.reader_tx(reader_id) as conn:
        prefs = await companion_settings(conn, reader_id)
        book = await open_book(conn, reader_id)
        if book is None:
            raise ApiError(409, "nothing_to_brief", "Open a book first. Then a briefing can start.")
        language, day = prefs["answer_language"], local_day(prefs["timezone"])
        if found := await find_briefing(conn, reader_id, book, day, language):
            return found
        made = await (
            await conn.execute(
                "select count(*) as n from briefings where reader_id = %s and local_date = %s",
                (reader_id, day),
            )
        ).fetchone()
        assert made is not None
        # A jump ahead moves the place, but not what the reader has read.
        place = min(book["current_seq"], book["furthest_seq"])
        passages = await _scene(conn, book["id"], place)
        notes = await _memories(
            conn, reader_id, book["id"], book["furthest_seq"], passages, language
        )
        where = await _where(conn, book["id"], book["current_seq"])
        if made["n"] < MAX_EACH_DAY:
            await enforce_limits(conn, reader_id, sarvam)

    log = CallLog()
    checked: CheckedBrief | None = None
    if made["n"] < MAX_EACH_DAY and passages:
        try:
            checked = await _write(db, sarvam, log, reader_id, book, language, passages)
        finally:
            async with db.reader_tx(reader_id) as conn:
                await log.save(conn, reader_id)

    parts, memory_id = _parts(book, where, language, passages, notes, checked)
    async with db.reader_tx(reader_id) as conn:
        # The database refuses a memory that was corrected or deleted while the model was writing.
        plain = [p for p in parts if p["kind"] != "memory"]
        for some, source in ((parts, memory_id), (plain, None)):
            saved = await conn.execute(
                "insert into briefings (reader_id, book_id, local_date, language, current_seq,"
                " furthest_seq, parts, memory_id, prompt_version)"
                " values (%s, %s, %s, %s, %s, %s, %s, %s, %s) on conflict do nothing",
                (
                    reader_id, book["id"], day, language, book["current_seq"],
                    book["furthest_seq"], Jsonb(some), source, BRIEF_PROMPT if checked else None,
                ),
            )  # fmt: skip
            if saved.rowcount:
                break
        found = await find_briefing(conn, reader_id, book, day, language)
    assert found is not None
    return found


async def find_briefing(
    conn: Connection, reader_id: UUID, book: dict[str, Any], day: date, language: str
) -> dict[str, Any] | None:
    """Today's briefing for the present place. Another place needs another briefing."""
    return await (
        await conn.execute(
            "select f.id, f.book_id, b.title as book_title, f.language, f.current_seq,"
            " f.created_at, f.audio_seconds::float as audio_seconds, f.parts"
            " from briefings f join books b on b.id = f.book_id"
            " where f.reader_id = %s and f.book_id = %s and f.local_date = %s"
            " and f.current_seq = %s and f.language = %s",
            (reader_id, book["id"], day, book["current_seq"], language),
        )
    ).fetchone()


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
            "select c.title as chapter_title, coalesce(sum(array_length(regexp_split_to_array("
            " trim(p.content), '\\s+'), 1)) filter (where p.seq > %(seq)s), 0)::int as words"
            " from chapters c join passages p on p.chapter_id = c.id"
            " where c.book_id = %(book)s and %(seq)s between c.first_seq and c.last_seq"
            " group by c.id",
            {"book": book_id, "seq": seq},
        )
    ).fetchone()
    assert row is not None
    return row


async def _memories(
    conn: Connection,
    reader_id: UUID,
    book_id: UUID,
    limit: int,
    passages: list[Passage],
    language: str,
) -> list[dict[str, Any]]:
    """The reader's own thoughts about this book that are nearest to the scene. The first is used.

    The last three that a briefing used come only when there is nothing else.
    """
    rows = await (
        await conn.execute(
            "with scene as (select extensions.avg(p.embedding) as embedding from passages p"
            "  where p.id = any(%(scene)s) and p.embedding is not null),"
            " used as (select f.memory_id from briefings f where f.reader_id = %(reader)s"
            "  and f.memory_id is not null order by f.created_at desc limit 3)"
            " select m.id, m.kind, m.text from memories m, scene"
            " where m.reader_id = %(reader)s and m.status = 'active' and m.book_id = %(book)s"
            " and m.text <> all(%(language)s)"
            " and not exists (select 1 from reader_events e join passages p on p.id = e.passage_id"
            "  where e.event_id = any(m.event_ids) and p.seq > %(limit)s)"
            " order by m.id in (select memory_id from used),"
            " m.embedding operator(extensions.<=>) scene.embedding nulls last, m.updated_at desc"
            " limit 3",
            {
                "scene": [p.id for p in passages],
                "reader": reader_id,
                "book": book_id,
                "limit": limit,
                "language": list(LANGUAGE_MEMORY.values()),
            },
        )
    ).fetchall()
    notes = [row for row in rows if not is_wish(row["kind"], row["text"], False)]
    return await with_own_words(conn, reader_id, notes, language)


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
        {"role": "system", "content": brief_system_prompt(language, _SCENE_SIZE[language])},
        {"role": "user", "content": _user_message(passages)},
    ]
    for _ in range(2):
        try:
            raw = await sarvam.chat(messages, log, prompt_version=BRIEF_PROMPT, max_tokens=700)
        except SarvamError:
            return None  # The place and the time are still true, so the briefing is only shorter.
        try:
            checked = check_brief(raw, passages, language)
            await _refuse_unread_names(db, reader_id, book, language, passages, checked)
            return checked
        except InvalidAnswer as problem:
            log.rows[-1].update(status="invalid_output", error_code="invalid_brief")
            messages += [
                {"role": "assistant", "content": raw[:2500] or "(empty)"},
                {
                    "role": "user",
                    "content": f"{problem} Write the full reply again in the required layout.",
                },
            ]
    return None


def _user_message(passages: list[Passage]) -> str:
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


# "My husband" from Serene's voice sounds as if Serene were the person in the book.
_FIRST_PERSON = re.compile(
    r"\b(?:I|[Mm](?:e|y|ine|yself))\b"
    r"|(?:^|\s)(?:मैं|मैंने|मुझे|मुझसे|मुझको|मुझमें|मेरा|मेरी|मेरे)(?=[\s,.?!।]|$)"
    r"|(?:^|\s)(?:ನನ್ನ|ನನಗ|ನಾನ)"
)


def check_brief(raw: str, passages: list[Passage], language: str) -> CheckedBrief:
    sections = sections_of(raw, _HEADING)
    if not {"SCENE", "CITATIONS", "QUESTION"} <= sections.keys():
        raise InvalidAnswer("The reply did not follow the required layout.")
    sources = {f"P{i}": p.content for i, p in enumerate(passages, start=1)}
    names = [n.strip(" .") for n in re.split(r"[,\n]", sections.get("NAMES", ""))]
    names = [n for n in names if 1 < len(n) < 60]
    scene = check_prose(sections["SCENE"], language, 420, names)
    quotes = find_citations(sections["CITATIONS"], sources)
    if not quotes:
        raise InvalidAnswer(
            "No citation matched. Copy each quote exactly, word for word, from the named passage."
        )
    question = check_prose(sections["QUESTION"], language, 200, names)
    if not question.endswith("?") or len(re.findall(r"[.!?।](?:\s|$)", question)) != 1:
        raise InvalidAnswer("QUESTION must be one sentence that ends with a question mark.")
    if _FIRST_PERSON.search(f"{scene} {question}"):
        raise InvalidAnswer(
            "You are not a person in the book. Do not write I, me or my in any language. Where the"
            " text says I, write the narrator; where it says my husband, the narrator's husband."
        )
    if re.search(r"[\u0900-\u0963\u0C80-\u0CFF][A-Za-z]", f"{scene} {question}"):
        raise InvalidAnswer("Do not mix two scripts in one word. Use another word for it.")
    if names and not any(name in scene for name in names):
        # A name in another script is often a different name: Bimala became "Bindali".
        raise InvalidAnswer("Write each name in English letters, as the passages spell it.")
    return CheckedBrief(scene, quotes, question, names)


async def _refuse_unread_names(
    db: Database,
    reader_id: UUID,
    book: dict[str, Any],
    language: str,
    passages: list[Passage],
    checked: CheckedBrief,
) -> None:
    written = [checked.scene, checked.question]
    names = list(checked.names)
    if language == "en":
        names += [name for text in written for name in latin_names(text)]
    openers = re.findall(r"(?:^|[.!?] )([A-Z][a-z]+)", " ".join(written))
    known = " ".join(p.content for p in passages)
    async with db.reader_tx(reader_id) as conn:
        leaked = await retrieval.leaked_names(
            conn, book["id"], book["furthest_seq"], names, known, openers
        )
    if leaked:
        raise InvalidAnswer(
            "The reply used a name that the passages do not contain. Use only what they say."
        )


def _parts(
    book: dict[str, Any],
    where: dict[str, Any],
    language: str,
    passages: list[Passage],
    notes: list[dict[str, Any]],
    checked: CheckedBrief | None,
) -> tuple[list[dict[str, Any]], UUID | None]:
    """The spoken order. When it is too long, the time goes first and then the reminder."""
    chapter = _spoken(where["chapter_title"])
    place = _PLACE[language].format(title=book["title"], chapter=chapter)
    if chapter.lower().startswith("chapter"):
        place = place.replace("the chapter Chapter", "Chapter")
    parts: list[dict[str, Any]] = [
        {
            "kind": "place",
            "text": place,
            "evidence": {"chapter_title": where["chapter_title"], "seq": book["current_seq"]},
        }
    ]
    memory_id: UUID | None = None
    if checked:
        by_ref = {f"P{i}": p for i, p in enumerate(passages, start=1)}
        quotes = [{"seq": by_ref[q.ref].seq, "quote": q.quote} for q in checked.quotes]
        parts.append({"kind": "scene", "text": checked.scene, "evidence": {"quotes": quotes}})
    if notes:
        memory_id = notes[0]["id"]
        evidence = {"memory_id": str(memory_id)}
        parts.append({"kind": "memory", "text": notes[0]["said"], "evidence": evidence})
    if checked:
        parts.append({"kind": "question", "text": checked.question, "evidence": None})
    minutes = round(where["words"] / WORDS_PER_MINUTE)
    if 2 <= minutes <= 30:
        evidence = {"words": where["words"], "minutes": minutes}
        text = _MINUTES[language].format(m=minutes)
        parts.append({"kind": "time", "text": text, "evidence": evidence})
    for extra in ("time", "memory"):
        if spoken_seconds(parts, language) > MAX_SECONDS:
            parts = [p for p in parts if p["kind"] != extra]
            memory_id = None if extra == "memory" else memory_id
    return parts, memory_id


def _spoken(title: str) -> str:
    """ "CHAPTER II. The Pool of Tears" is read aloud as "The Pool of Tears"."""
    short = re.sub(r"^\s*chapter\s+(?:[ivxlc]+|\d+|\w+)[.:\s—-]+(?=\S)", "", title, flags=re.I)
    return short.strip(" .") or title


def spoken_seconds(parts: list[dict[str, Any]], language: str) -> float:
    return len(spoken_text(parts)) / CHARS_PER_SECOND[language]


def spoken_text(parts: list[dict[str, Any]]) -> str:
    return " ".join(p["text"] for p in parts)


async def speak_briefing(
    db: Database, sarvam: SarvamClient, reader_id: UUID, briefing_id: UUID
) -> bytes:
    """The audio of one saved briefing. It is made once and deleted with the briefing."""
    async with db.reader_tx(reader_id) as conn:
        row = await (
            await conn.execute(
                "select audio, parts, language from briefings where id = %s and reader_id = %s",
                (briefing_id, reader_id),
            )
        ).fetchone()
        if row is None:
            raise not_found("This briefing")
        if row["audio"]:
            return bytes(row["audio"])
        await enforce_limits(conn, reader_id, sarvam)
    log = CallLog()
    audio: bytes | None = None
    try:
        audio = await sarvam.synthesize(spoken_text(row["parts"]), row["language"], log)
    except SarvamError:
        audio = None
    async with db.reader_tx(reader_id) as conn:
        await log.save(conn, reader_id)
        if audio and len(audio) < 2_000_000:
            await conn.execute(
                "update briefings set audio = %s, audio_seconds = %s where id = %s",
                (audio, mp3_seconds(audio), briefing_id),
            )
    if audio is None:
        raise ApiError(503, "speech_unavailable", "Audio is not available now. Read the text.")
    return audio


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
