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
from mitro.languages import language_of, nfc, numbers, rule, texts, whole_words

WORDS_PER_MINUTE = 180  # For a reader who set no pace. Unhurried, for English prose.
MAX_MINUTES = 180

ONES = "one two three four five six seven eight nine".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_TEENS = "ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_NUMBERS = {
    **{word: number for number, word in enumerate([*ONES, *_TEENS], start=1)},
    **{word: number for number, word in zip(range(20, 100, 10), TENS, strict=True)},
    "hundred": 100,
    "ಐದು": 5, "ಹತ್ತು": 10, "ಹತ್ತೇ": 10, "ಹದಿನೈದು": 15, "ಇಪ್ಪತ್ತು": 20, "ಮೂವತ್ತು": 30, "ನಲವತ್ತು": 40,
    "पाँच": 5, "पांच": 5, "दस": 10, "पंद्रह": 15, "पन्द्रह": 15, "बीस": 20, "तीस": 30, "चालीस": 40,
    # "One minute" is a way to say "wait".
    **{word: value for word, value in numbers().items() if value >= 5},
}  # fmt: skip
# The longest first: a number word can start with a shorter one.
_OTHERS = "|".join(
    sorted((re.escape(word) for word in _NUMBERS if not word.isascii()), key=len, reverse=True)
)
_WORD = (
    rf"(?:(?:(?:a|one) hundred(?: and)?[ -])?(?:(?:{'|'.join(TENS)})(?:[ -](?:{'|'.join(ONES)}))?"
    rf"|{'|'.join(_TEENS)}|{'|'.join(ONES)})|(?:a|one) hundred)\b"
)
# "छब्बीस" is 26. The "बीस" at its end is not a number, so a number starts after a space or a mark.
_START = r"(?:^|(?<=[\s,(/~–—-]))"
_NUMBER = rf"(?:\d{{1,3}}|{_WORD}|{_OTHERS})"
_MINUTES = (
    rf"(?:{_NUMBER}(?:\s*(?:or|to|-|–|—)\s*|\s+))??(?P<minutes>{_NUMBER})\s*-?\s*"
    rf"(?:mins?\b|minutes?\b|nimisha|(?:ನಿಮಿಷ|ನಿಮ್ಷ|मिनट|मिनिट|{rule('minute')})[^\s.,!?;:।]*)"
)
_HOURS = (
    rf"(?:(?P<hours>\d{{1,2}}(?:\.5)?|{_WORD}|an?)(?P<and_half> and a half)?\s*-?\s*"
    rf"(?:hours?|hrs?)\b(?P<half_more> and a half)?|(?P<one>ಒಂದು ಗಂಟೆ|एक घंट[ाे]|{rule('hour')}))"
)
_HALF_HOUR = rf"(?P<half>half an hour|half hour|ಅರ್ಧ ಗಂಟೆ|ಅರ್ಧ ತಾಸು|आधा घंटा|आधे घंटे|{rule('half_hour')})"
_TIME = re.compile(
    rf"{_START}(?:{_HALF_HOUR}|{_HOURS}(?:\s*(?:,|&|and\b|ಮತ್ತು|और)?\s*{_MINUTES})?"
    rf"|{_MINUTES.replace('?P<minutes>', '?P<only>')})",
    re.IGNORECASE,
)

# "Alice waits ten minutes" is a thought about the book, also with an "I" in it. To lose a thought
# is worse than to miss a plan. So the text says only the time, or it says it like "I have".
_SMALL = frozenset(
    "a an about again all almost also am and another approximately are around at available barely"
    " be bed bedtime before break bus busy but can change currently day dinner do enough evening"
    " exactly extra feel fine for free full get give good got guess hardly have hello hey hi i i'll"
    " i'm i've im in instead is it it's ive just least left less let's like long lunch make"
    " manage max maximum maybe me minimum mitro moment more morning most my nearly need next night"
    " no not now of off office ok okay on only or perhaps plan please probably quick quiet read"
    " reading ready right roughly school session set short so some sorry spare spend sure thank"
    " thanks that that's the then there there's these think this time tired to today tonight too"
    " tops train under until up very want was we we've week well whole with work would yes you"
    " ide nanage nanna hatra ivattu mujhe matra aste ashte mere paas aaj sirf bas abhi hai hain"
    " ಇವತ್ತು ಇಂದು ಈಗ ಇಂದಿಗೆ ರಾತ್ರಿ ಸಂಜೆ ಬೆಳಿಗ್ಗೆ ನನ್ನ ನನಗೆ ನಾನು ಹತ್ರ ಹತ್ತಿರ ಬಳಿ ಕೇವಲ ಬರೀ ಬರಿ ಸುಮಾರು ಮಾತ್ರ"
    " ಅಷ್ಟೇ ಅಷ್ಟೆ ಇದೆ ಇರೋದು ಇರುವುದು ಸಿಗುತ್ತೆ ಸಮಯ ಟೈಮ್ ಬಿಡುವು ಓದಲು ಓದೋಕೆ ಓದಬಹುದು ಓದುತ್ತೇನೆ ಓದ್ತೀನಿ ಎಷ್ಟು"
    " ಸಾಕು ಕೊಡಿ ಹೌದು ಸರಿ"
    " आज अभी रात शाम सुबह मेरे मुझे मैं पास सिर्फ सिर्फ़ केवल बस ही करीब क़रीब लगभग है हैं समय टाइम वक्त वक़्त"
    " के की का लिए में से तक पढ़ने पढ़ पढ़ना पढ़ूँगा पढ़ूँगी पढ़ूंगा पढ़ूंगी सकता सकती हूँ हूं"
    " कितना खाली फ्री हाँ हां ठीक"
    " फक्त आत्ता माझ्याकडे".split()  # Marathi, in the script of Hindi.
)
_AMOUNT = (
    r"(?:\s+(?:about|around|roughly|approximately|maybe|perhaps|like|only|just|another|nearly"
    r"|almost|barely|hardly|exactly|at|most|least|max|up|to|under|less|more|no|than|a|an|the|for"
    r"|free|spare|some|these|extra|ಕೇವಲ|ಬರೀ|ಸುಮಾರು|ಈಗ|ಇವತ್ತು|बस|सिर्फ|सिर्फ़|केवल|अभी|आज|करीब|लगभग))*"
)
_I_HAVE = re.compile(
    rf"(?:\b(?:i|we)(?:(?:'ve|\s+have|\s+got|\s+get){_AMOUNT}(?:\s+got)?"
    rf"|{_AMOUNT}\s+(?:have|got|get)(?:\s+got)?"
    rf"|(?:'m|'re|\s+am|\s+are){_AMOUNT}\s+free"
    rf"|(?:'ll|'d|\s+(?:will|can|could|want|would|am|plan)){_AMOUNT}(?:\s+(?:like|going|love))?"
    rf"{_AMOUNT}\s+(?:read|spare|manage|give|do|spend)(?:\s+(?:it|this|you|the book))?)"
    rf"|(?:^|\s)(?:मेरे पास|हमारे पास|ನನ್ನ (?:ಹತ್ರ|ಹತ್ತಿರ|ಬಳಿ))){_AMOUNT}\s*$",
    re.IGNORECASE,
)
_WHY_SHORT = re.compile(
    r"\W*(?:sorry\W+)?(?:i'?m|i am|it's|it is|today (?:is|was)|busy|tired|late|not much|no time)\b"
    r"|\W*(?:(?:ಇವತ್ತು|ಇಂದು|आज)\s+)?(?:ಕೆಲಸ|ಬ್ಯುಸಿ|ಸುಸ್ತು|काम|व्यस्त|थक)",
    re.IGNORECASE,
)
# A question about the book can hold a time. A question for a plan asks what fits in it.
_QUESTION = re.compile(
    r"\W*(?:who|what|why|when|where|which|how|is|are|was|were|did|does|do|can|could|should|will"
    r"|would|explain|tell me|translate)\b",
    re.IGNORECASE,
)
_WHAT_FITS = re.compile(
    r"\b(?:can|could|should|do) (?:i|we) (?:read|get|go|finish|do|manage|cover|reach)\b"
    rf"[\w\s]{{0,40}}\b(?:in|for|with|within){_AMOUNT}\s*$"
    rf"|^\W*(?:can|could|will|would) you (?:please )?(?:give|make|suggest|plan)\b[\w\s]{{0,30}}$",
    re.IGNORECASE,
)
_NOT_FREE = re.compile(
    r"\s*(?:of (?!reading|time|free)|ago|late\b|early|away|behind)", re.IGNORECASE
)
_LONGEST = 25  # Words. A longer text is a thought.
# The rules above know English, Kannada and Hindi. In the other languages, a short text or a word
# for "me" or "today" says whose time it is.
_STRICT = ("en", "kn", "hi")
_OTHER_MY_TIME = re.compile(whole_words("my_time"))


def minutes_in(text: str) -> int | None:
    """The time that the reader says they have, or None when the text is about something else."""
    text = nfc(text).replace("’", "'")
    match = _TIME.search(text)
    if match is None or not _is_mine(text[: match.start()], text[match.end() :]):
        return None
    if match["half"]:
        found = 30
    else:
        hours = 1 if match["one"] else _number(match["hours"])
        hours += 0.5 if match["and_half"] or match["half_more"] else 0
        found = round(hours * 60 + _number(match["minutes"] or match["only"]))
    return min(found, MAX_MINUTES) if found else None


def _number(said: str | None) -> float:
    if not said:
        return 0
    if said[0].isdigit():
        return float(said)
    if said.lower() in ("a", "an"):
        return 1
    if not said.isascii():
        return _NUMBERS[said]
    words = [word for word in re.split(r"[ -]", said.lower()) if word not in ("a", "and")]
    if "hundred" in words:  # "one hundred and five": the "one" is not a part of the sum.
        words = words[words.index("hundred") :]
    return sum(_NUMBERS[word] for word in words)


def _is_mine(before: str, after: str) -> bool:
    if len(before.split()) + len(after.split()) > _LONGEST:
        return False
    if _QUESTION.match(before):
        return bool(_WHAT_FITS.search(before))
    if re.match(r"\W*(?:(?:today|yesterday) )?(?:i|we)(?:'ve| have)?(?: just| already)? read\b",
                before, re.IGNORECASE):  # fmt: skip
        return False  # "I read for ten minutes" tells what was.
    rest = f"{before} {after}"
    if _only_small(rest):
        return True
    # Hindi and Marathi share "आज", so the language decides before the words do.
    if language_of(rest, "hi") not in _STRICT:
        return len(rest.split()) <= 2 or _OTHER_MY_TIME.search(rest) is not None
    mine = _I_HAVE.search(before)
    if mine is None or re.search(r"[“”\"]", before) or _NOT_FREE.match(after):
        return False
    first = before[: mine.start()]
    return _only_small(first) or (_WHY_SHORT.match(first) is not None and len(first.split()) <= 8)


def _only_small(text: str) -> bool:
    words = (word.strip(" .,!?;:।()-–—&…") for word in text.lower().split())
    return all(not word or word in _SMALL for word in words)


async def make_plan(
    conn: Connection, reader_id: UUID, book_id: UUID, minutes: int, pace: int, day: date
) -> dict[str, Any]:
    """`pace` is the words that the reader reads in a minute."""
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
    budget = minutes * pace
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


_PLAN = texts("plan")


async def plan_left(
    conn: Connection, plan: dict[str, Any], current_seq: int, pace: int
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
    return {"words": row["words"], "minutes": max(2, round(row["words"] / pace))}


def plan_text(plan: dict[str, Any], language: str) -> str:
    whole, part = _PLAN[language]
    words = max(50, round(plan["words"] / 50) * 50)
    return (whole if plan["ends_chapter"] else part).format(m=plan["minutes"], w=words)
