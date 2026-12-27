"""How far a reader gets in the time that they have. Plain counting, no model.

A plan can end after the reader's place. So it tells a number of words and the end of a chapter,
and never a title or a word of what comes.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any
from uuid import UUID

from mitro.companion.settings import lock_briefings
from mitro.db import Connection
from mitro.errors import ApiError

WORDS_PER_MINUTE = 180  # An unhurried pace for English prose, also for a second language.
MAX_MINUTES = 180

_NUMBERS = {
    "five": 5, "ten": 10, "fifteen": 15, "twenty": 20, "twenty five": 25, "twenty-five": 25,
    "thirty": 30, "forty": 40, "forty five": 45, "forty-five": 45, "sixty": 60,
    "ಐದು": 5, "ಹತ್ತು": 10, "ಹತ್ತೇ": 10, "ಹದಿನೈದು": 15, "ಇಪ್ಪತ್ತು": 20, "ಮೂವತ್ತು": 30, "ನಲವತ್ತು": 40,
    "पाँच": 5, "पांच": 5, "दस": 10, "पंद्रह": 15, "पन्द्रह": 15, "बीस": 20, "तीस": 30, "चालीस": 40,
}  # fmt: skip
_WORDS = "|".join(sorted(map(re.escape, _NUMBERS), key=len, reverse=True))
_MINUTES = re.compile(
    rf"(?<!\w)(\d{{1,3}}|{_WORDS})\s*[- ]?\s*(?:mins?\b|minutes?\b|nimisha|ನಿಮಿಷ|ನಿಮ್ಷ|मिनट|मिनिट)",
    re.IGNORECASE,
)
_HALF_HOUR = re.compile(r"half an hour|half hour|ಅರ್ಧ ಗಂಟೆ|ಅರ್ಧ ತಾಸು|आधा घंटा|आधे घंटे", re.IGNORECASE)
_HOUR = re.compile(r"\b(?:an|one|1) hour\b|ಒಂದು ಗಂಟೆ|एक घंटा|एक घंटे", re.IGNORECASE)
# "Alice waits ten minutes" is a thought about the book. A plan speaks about the reader's time.
_MY_TIME = re.compile(
    r"\b(?:i|i've|i'm|my|me|we|only|just|today|tonight|now|free|got|spare)\b"
    r"|ನನ್ನ|ನನಗೆ|ಇವತ್ತು|ಇಂದು|ಈಗ|ಮಾತ್ರ|ಅಷ್ಟೇ|ಇದೆ|मेरे|मुझे|आज|अभी|सिर्फ|केवल|बस|ही",
    re.IGNORECASE,
)


def minutes_in(text: str) -> int | None:
    """The time that the reader says they have, or None when the text is about something else."""
    if len(text.split()) > 4 and not _MY_TIME.search(text):
        return None
    if match := _MINUTES.search(text):
        found = _NUMBERS.get(match[1].lower()) or (int(match[1]) if match[1].isdigit() else 0)
    elif _HALF_HOUR.search(text):
        found = 30
    elif _HOUR.search(text):
        found = 60
    else:
        return None
    return min(found, MAX_MINUTES) if found else None


async def make_plan(
    conn: Connection, reader_id: UUID, book_id: UUID, minutes: int, day: date
) -> dict[str, Any]:
    await lock_briefings(conn, reader_id)
    progress = await (
        await conn.execute(
            "select current_seq from reading_progress where reader_id = %s and book_id = %s",
            (reader_id, book_id),
        )
    ).fetchone()
    if progress is None:
        raise ApiError(409, "not_started", "Open the book first.")
    start = progress["current_seq"]
    rows = await (
        await conn.execute(
            "select p.seq, p.seq = c.last_seq as ends,"
            " sum(array_length(regexp_split_to_array(trim(p.content), '\\s+'), 1))"
            "  over (order by p.seq)::int as words"
            " from passages p join chapters c on c.id = p.chapter_id"
            " where p.book_id = %s and p.seq >= %s order by p.seq limit 900",
            (book_id, start),
        )
    ).fetchall()
    budget = minutes * WORDS_PER_MINUTE
    fits = [row for row in rows if row["words"] <= budget] or rows[:1]
    stop = fits[-1]
    # The end of a chapter is the best place to stop when it is about as far.
    ends = [r for r in rows if r["ends"] and 0.7 * budget <= r["words"] <= 1.15 * budget]
    if ends:
        stop = min(ends, key=lambda row: abs(row["words"] - budget))
    await conn.execute(
        "insert into reading_plans (reader_id, book_id, local_date, minutes, from_seq, to_seq,"
        " words) values (%s, %s, %s, %s, %s, %s, %s) on conflict (reader_id, book_id, local_date)"
        " do update set minutes = excluded.minutes, from_seq = excluded.from_seq,"
        " to_seq = excluded.to_seq, words = excluded.words, created_at = now()",
        (reader_id, book_id, day, minutes, start, stop["seq"], stop["words"]),
    )
    # Today's briefing tells the old plan. The next one tells this plan, with the same scene.
    await conn.execute(
        "update briefings set stale = true"
        " where reader_id = %s and book_id = %s and local_date = %s",
        (reader_id, book_id, day),
    )
    plan = await get_plan(conn, reader_id, book_id, day)
    assert plan is not None
    return plan


async def get_plan(
    conn: Connection, reader_id: UUID, book_id: UUID, day: date
) -> dict[str, Any] | None:
    """`chapter_title` is the chapter where the reader starts, which they already know."""
    return await (
        await conn.execute(
            "select r.book_id, r.minutes, r.from_seq, r.to_seq, r.words,"
            " c.title as chapter_title, exists (select 1 from chapters e where"
            "  e.book_id = r.book_id and e.last_seq = r.to_seq) as ends_chapter"
            " from reading_plans r join chapters c on c.book_id = r.book_id"
            "  and r.from_seq between c.first_seq and c.last_seq"
            " where r.reader_id = %s and r.book_id = %s and r.local_date = %s"
            # A plan that is read is done.
            " and exists (select 1 from reading_progress p where p.reader_id = r.reader_id"
            "  and p.book_id = r.book_id and p.current_seq <= r.to_seq)",
            (reader_id, book_id, day),
        )
    ).fetchone()


_PLAN = {
    "en": (
        "{m} minutes is a good amount. Read about {w} words, up to the end of a chapter.",
        "{m} minutes is a good amount. Read about {w} words. Your stop is marked in the book.",
    ),
    "kn": (
        "{m} ನಿಮಿಷ ಸಾಕು. ಸುಮಾರು {w} ಪದಗಳನ್ನು, ಅಧ್ಯಾಯದ ಕೊನೆಯವರೆಗೆ ಓದಿ.",
        "{m} ನಿಮಿಷ ಸಾಕು. ಸುಮಾರು {w} ಪದಗಳನ್ನು ಓದಿ. ಎಲ್ಲಿ ನಿಲ್ಲಬೇಕು ಎಂದು ಪುಸ್ತಕದಲ್ಲಿ ಗುರುತು ಇದೆ.",
    ),
    "hi": (
        "{m} मिनट काफ़ी हैं। लगभग {w} शब्द, अध्याय के अंत तक पढ़िए।",
        "{m} मिनट काफ़ी हैं। लगभग {w} शब्द पढ़िए। कहाँ रुकना है, यह किताब में दिखेगा।",
    ),
}


async def plan_left(
    conn: Connection, plan: dict[str, Any], current_seq: int
) -> dict[str, int] | None:
    """The minutes and words that are left of a plan, when the reader has begun it."""
    if current_seq <= plan["from_seq"]:
        return None
    row = await (
        await conn.execute(
            "select coalesce(sum(array_length(regexp_split_to_array(trim(content), '\\s+'), 1)),"
            " 0)::int as words from passages where book_id = %s and seq between %s and %s",
            (plan["book_id"], current_seq, plan["to_seq"]),
        )
    ).fetchone()
    assert row is not None
    return {"words": row["words"], "minutes": max(2, round(row["words"] / WORDS_PER_MINUTE))}


def plan_text(plan: dict[str, Any], language: str) -> str:
    whole, part = _PLAN[language]
    words = max(50, round(plan["words"] / 50) * 50)
    return (whole if plan["ends_chapter"] else part).format(m=plan["minutes"], w=words)
