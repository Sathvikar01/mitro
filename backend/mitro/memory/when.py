"""The day, the days or the reading session that a question names, in the reader's time zone.

Plain rules read the time words, so no model has to know what day it is. The search for saved words
then looks only there, and it never takes another day instead. The rules read English, Kannada and
Hindi, also in English letters. For the other languages they read the English translation.

The time words are cut out of the question. Without that, "last Sunday" looks like "the last note".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from mitro.db import Connection
from mitro.languages import nfc

_DAY = timedelta(days=1)
_WEEKDAYS = (
    r"monday|सोमवार|ಸೋಮವಾರ|som[ae]?va+ra?",
    r"tuesday|मंगलवार|ಮಂಗಳವಾರ|mangal[ae]?va+ra?",
    r"wednesday|बुधवार|ಬುಧವಾರ|budh[ae]?va+ra?",
    r"thursday|गुरुवार|गुरूवार|बृहस्पतिवार|वीरवार|ಗುರುವಾರ|guru?va+ra?",
    r"friday|शुक्रवार|ಶುಕ್ರವಾರ|shukr[ae]?va+ra?",
    r"saturday|शनिवार|ಶನಿವಾರ|shani?va+ra?",
    r"sunday|रविवार|इतवार|ಭಾನುವಾರ|ರವಿವಾರ|ravi?va+ra?|itva+r|bha+nuva+ra?",
)
_MONTHS = (
    r"jan(?:uary)?|जनवरी|ಜನವರಿ",
    r"feb(?:ruary)?|फ़रवरी|फरवरी|ಫೆಬ್ರವರಿ|ಫೆಬ್ರುವರಿ",
    r"mar(?:ch)?|मार्च|ಮಾರ್ಚ್",
    r"apr(?:il)?|अप्रैल|ಏಪ್ರಿಲ್",
    r"may|मई|ಮೇ",
    r"june?|जून|ಜೂನ್",
    r"july?|जुलाई|ಜುಲೈ",
    r"aug(?:ust)?|अगस्त|ಆಗಸ್ಟ್",
    r"sep(?:t(?:ember)?)?|सितंबर|सितम्बर|ಸೆಪ್ಟೆಂಬರ್",
    r"oct(?:ober)?|अक्टूबर|अक्तूबर|ಅಕ್ಟೋಬರ್",
    r"nov(?:ember)?|नवंबर|नवम्बर|ನವೆಂಬರ್",
    r"dec(?:ember)?|दिसंबर|दिसम्बर|ಡಿಸೆಂಬರ್",
)
_NUMBERS = (
    r"one|an?|एक|ಒಂದು|ek|ondu",
    r"two|दो|ಎರಡು|do|eradu",
    r"three|तीन|ಮೂರು|teen|mu+ru",
    r"four|चार|ನಾಲ್ಕು|cha+r|na+lku",
    r"five|पाँच|पांच|ಐದು|pa+nch|aidu",
    r"six|छह|छः|छे|ಆರು|chh?e|a+ru",
    r"seven|सात|ಏಳು|sa+t|e+lu",
    r"eight|आठ|ಎಂಟು|a+th|entu",
    r"nine|नौ|ಒಂಬತ್ತು|nau|ombattu",
    r"ten|दस|ಹತ್ತು|das|hattu",
)
# The hours of a part of the day. A night goes on after midnight.
_PARTS = {
    (4, 12): r"morning|सुबह|सवेरे|ಬೆಳಿಗ್ಗೆ|ಬೆಳಗ್ಗೆ|subah|beligge",
    (12, 17): r"afternoon|दोपहर|ಮಧ್ಯಾಹ್ನ|dopahar|madhya+hna",
    (17, 24): r"evening|शाम|ಸಂಜೆ|sha+m|sanje",
    (18, 28): r"night|रात|ರಾತ್ರಿ|ra+t|ra+tri",
}


def _any(patterns: tuple[str, ...]) -> str:
    return "|".join(patterns)


# `\b` is wrong next to the vowel signs of Hindi and Kannada, so these look at the script.
_B, _E = r"(?<![\w\u0900-\u097F\u0C80-\u0CFF])", r"(?![\w\u0900-\u097F\u0C80-\u0CFF])"
_LAST = r"last|previous|past|पिछले|पिछली|बीते|गुज़रे|गुजरे|ಕಳೆದ|ಹೋದ|ಹಿಂದಿನ|pi[ck]?h+l[ei]|kaleda|hoda|hindina"
_THIS = r"this|इस|ಈ|is|ee"
_PART = (
    rf"(?:\s+(?:(?:in|at) (?:the )?)?(?P<part>{_any(tuple(_PARTS.values()))})(?: (?:को|में|ko))?)?"
)
_OF_DAY = r"(?:'s)?(?:\s*(?:को|के दिन|ko)|ದಂದು|ದ ದಿನ| dina)?"
_N = rf"(?P<n>\d{{1,3}}|{_any(_NUMBERS)})"
_AGO = r"(?:ago|back|पहले|ಹಿಂದೆ|pe?hle|pahale|hinde)"
_DAYS = r"(?:days?|दिनों|दिन|ದಿನಗಳಲ್ಲಿ|ದಿನಗಳ|ದಿನದ|ದಿನ|din|dinagala|dinada|dina)"
_WEEKS = r"(?:weeks?|हफ़्तों|हफ्तों|हफ़्ते|हफ्ते|हफ़्ता|हफ्ता|सप्ताह|ವಾರಗಳ|ವಾರದಲ್ಲಿ|ವಾರದ|ವಾರ|ha[pf]h?te|va+ragala|va+rada|va+ra)"
_MONTHLY = r"(?:months?|महीनों|महीने|महीना|ತಿಂಗಳುಗಳ|ತಿಂಗಳಲ್ಲಿ|ತಿಂಗಳ|ತಿಂಗಳು|mahi+ne|tingalu?a?)"

_RULES: tuple[tuple[str, str], ...] = tuple(
    (name, rf"{_B}{pattern}{_E}")
    for name, pattern in (
        # Nobody can tell which day this is. "The other day" only means "before", so it names no time.
        (
            "ambiguous",
            r"(?:(?:an? )?(?:few|some|several|couple(?: of)?) (?:days|weeks|months) (?:ago|back)"
            r"|कुछ (?:दिनों|दिन|हफ़्तों|हफ्तों|हफ़्ते|हफ्ते) (?:पहले|की बात)|kuchh? di(?:n|no) pe?hle"
            r"|ಕೆಲವು (?:ದಿನಗಳ|ವಾರಗಳ) ಹಿಂದೆ|kelavu dinagala hinde)",
        ),
        (
            "session",
            r"(?:(?:in|during|from|of) )?(?:(?:my|the|our) )?(?:last|previous|earlier) (?:reading )?(?:session|sitting)"
            r"|(?:the )?last time (?:that )?i (?:read|was reading|opened)(?: (?:this|the|it)(?: book)?)?"
            r"|(?:पिछले|पिछली) (?:सत्र|सेशन|बैठक)(?: में)?"
            r"|पिछली बार (?:जब (?:मैंने|मैं) )?(?:पढ़ते|पढ़ा|पढ़ रह[ाी])(?: (?:समय|वक़्त|वक्त|था|थी))?"
            r"|(?:ಕಳೆದ|ಹಿಂದಿನ|ಹೋದ) (?:ಸೆಷನ್|ಅಧಿವೇಶನ)(?:‌?ನಲ್ಲಿ|ದಲ್ಲಿ)?"
            r"|(?:ಕಳೆದ|ಹಿಂದಿನ|ಹೋದ) (?:ಬಾರಿ|ಸಲ|ಸಾರಿ) (?:ಓದಿದಾಗ|ಓದುವಾಗ|ಓದಿದ್ದಾಗ)"
            r"|pi[ck]?h+l[ei] session(?: me(?:in)?)?|(?:kaleda|hindina|hoda) session(?:nalli)?",
        ),
        (
            "before_yesterday",
            rf"(?:the )?(?:day before yesterday|परसों|ಮೊನ್ನೆ|parso|monne){_PART}",
        ),
        ("last_night", r"last night"),
        ("yesterday", rf"(?:yesterday|कल|ನಿನ್ನೆ|kal|ninne)(?:'s|ಯ)?{_PART}"),
        ("today", rf"(?:earlier )?(?:today|आज|ಇಂದು|ಇವತ್ತು|aaj|ivattu|indu){_PART}"),
        ("days_ago", rf"{_N} {_DAYS} {_AGO}"),
        (
            "span_days",
            rf"(?:in |during |over )?(?:the )?(?:{_LAST}) {_N} {_DAYS}(?: (?:में|me|mein))?",
        ),
        (
            "span_weeks",
            rf"(?:in |during |over )?(?:the )?(?:{_LAST}) {_N} {_WEEKS}(?: (?:में|me|mein))?",
        ),
        ("weeks_ago", rf"{_N} {_WEEKS} {_AGO}"),
        ("months_ago", rf"{_N} {_MONTHLY} {_AGO}"),
        (
            "weekday_of_last_week",
            rf"(?:on )?(?P<day>{_any(_WEEKDAYS)}) (?:of )?(?:last|previous) week"
            rf"|(?:last|previous) week(?:'s)? (?:on )?(?P<day2>{_any(_WEEKDAYS)})",
        ),
        ("last_weekday", rf"(?:on )?(?:{_LAST}) (?P<day>{_any(_WEEKDAYS)}){_OF_DAY}{_PART}"),
        (
            "weekday",
            rf"(?:on (?P<day>{_any(_WEEKDAYS)}){_PART}"
            rf"|(?P<day2>{_any(_WEEKDAYS)})(?:\s*(?:को|के दिन|ko)|ದಂದು|ದ ದಿನ))",
        ),
        ("last_week", rf"(?:in |during )?(?:the )?(?:{_LAST}) {_WEEKS}(?: (?:में|me|mein))?"),
        ("this_week", rf"(?:in |during )?(?:{_THIS}) {_WEEKS}(?: (?:में|me|mein))?"),
        ("last_month", rf"(?:in |during )?(?:the )?(?:{_LAST}) {_MONTHLY}(?: (?:में|me|mein))?"),
        ("this_month", rf"(?:in |during )?(?:{_THIS}) {_MONTHLY}(?: (?:में|me|mein))?"),
        ("iso", r"(?:on )?(?P<year>\d{4})-(?P<month_number>\d{1,2})-(?P<date>\d{1,2})"),
        (
            "date",
            rf"(?:on )?(?:the )?(?:(?P<date>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<month>{_any(_MONTHS)})"
            rf"|(?P<month2>{_any(_MONTHS)}) (?P<date2>\d{{1,2}})(?:st|nd|rd|th)?)"
            r"(?:,? (?P<year>\d{4}))?(?: को|ರಂದು| ರಂದು| ko)?",
        ),
        (
            "numbers",
            r"(?:on (?P<date>\d{1,2})[/.](?P<month_number>\d{1,2})"
            r"|(?P<date2>\d{1,2})[/.-](?P<month_number2>\d{1,2})[/.-](?P<year>\d{4}))",
        ),
    )
)
_COMPILED = tuple((name, re.compile(pattern, re.IGNORECASE)) for name, pattern in _RULES)
_SAID = r"(?:say|said|ask(?:ed)?|wr[io]te|written|think|thought|note[d]?|mention(?:ed)?|mark(?:ed)?|call(?:ed)?)"
_FIRST = re.compile(
    rf"\bfirst (?:time|{_SAID})\b|\bmy (?:very )?first (?:note|question|thought|reflection|words|remark)"
    rf"|\bfirst (?:thing|note|question)(?: that)? i\b|\bi (?:ever )?first {_SAID}\b|\bi {_SAID} first\b"
    r"|पहली बार|सबसे पहले|ಮೊದಲ(?:ನೇ|ನೆಯ)? (?:ಬಾರಿ|ಸಲ|ಸಾರಿ)|ಮೊಟ್ಟಮೊದಲ|\bpe?hli baa?r\b|\bmodala(?:ne)? (?:ba+ri|sala)\b",
    re.IGNORECASE,
)
# Word boundaries distinguish quoted speech from apostrophes in contractions.
QUOTED = re.compile(r"""“[^”]*”|"[^"]*"|(?<!\w)['‘].*?['’](?!\w)""")
_CHANGE = re.compile(
    r"\b(?:chang(?:e[ds]?|ing) my (?:mind|view|opinion)|evolv(?:e[ds]?|ing)|over time|"
    r"my (?:\w+ ){0,6}(?:chang(?:e[ds]?|ing)|shift(?:ed)?)|what changed|"
    r"before and after|then and now|at first.{1,100}\bbut)\b"
    r"|\b(?:first|originally|initially|earlier|before|start)\b.{1,140}"
    r"\b(?:last|latest|now|later|then|afterwards?|finally|end|again|second)\b"
    r"|(?:सोच|राय|विचार).{0,40}बदल|(?:पहले|शुरू में).{1,120}(?:बाद|फिर|अब|आख़िर)"
    r"|(?:ಅಭಿಪ್ರಾಯ|ಅನಿಸಿಕೆ|ಯೋಚನೆ).{0,40}ಬದಲ|ಮೊದಲ.{1,120}(?:ನಂತರ|ಈಗ|ಕೊನೆ|ಮತ್ತೆ)",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class Named:
    """`what` is the first and the last day, with the hours. `rest` is the question without it."""

    what: tuple[date, date, tuple[int, int]] | Literal["session", "ambiguous"] | None
    rest: str


@dataclass(frozen=True, slots=True)
class When:
    """Where the search looks. Empty means everywhere."""

    start: datetime | None = None
    end: datetime | None = None
    session: UUID | None = None
    label: str = ""  # The days in numbers, which every language can read.
    nowhere: bool = False  # There is no earlier session.
    first: bool = False  # The oldest words about the thing, and not the newest ones.


def named(text: str, today: date) -> Named:
    """The first rule that fits. Quoted words belong to the book or to an older note."""
    text = nfc(text)
    plain = QUOTED.sub(lambda quote: " " * len(quote[0]), text)
    for name, rule in _COMPILED:
        for match in rule.finditer(plain):
            what = _resolve(name, match.groupdict(), today)
            if what is not None:
                rest = f"{text[: match.start()]} {text[match.end() :]}"
                rest = re.sub(r"\s+([?.!,।])", r"\1", " ".join(rest.split())).lstrip(" ,")
                return Named(what, rest)
    return Named(None, text)


def asks_change(text: str) -> bool:
    """A comparison needs both sides, even when the question starts with 'first'."""
    return bool(_CHANGE.search(QUOTED.sub(" ", nfc(text))))


def asks_first(text: str) -> bool:
    return bool(_FIRST.search(QUOTED.sub(" ", nfc(text)))) and not asks_change(text)


def _resolve(name: str, found: dict[str, Any], today: date) -> Any:
    def get(key: str) -> str | None:
        return found.get(key) or found.get(f"{key}2")

    if name in ("session", "ambiguous"):
        return name
    hours = _hours(found.get("part"))
    monday = today - today.weekday() * _DAY
    match name:
        case "today":
            return today, today, hours
        case "yesterday":
            return today - _DAY, today - _DAY, hours
        case "last_night":
            return today - _DAY, today - _DAY, (18, 28)
        case "before_yesterday":
            return today - 2 * _DAY, today - 2 * _DAY, hours
        case "days_ago":
            day = today - _number(found["n"]) * _DAY
            return day, day, hours
        case "span_days":
            return today - _number(found["n"]) * _DAY, today, hours
        case "span_weeks":
            return today - 7 * _number(found["n"]) * _DAY, today, hours
        case "weeks_ago":
            first = monday - 7 * _number(found["n"]) * _DAY
            return first, first + 6 * _DAY, hours
        case "last_week":
            return monday - 7 * _DAY, monday - _DAY, hours
        case "this_week":
            return monday, today, hours
        case "this_month":
            return today.replace(day=1), today, hours
        case "last_month" | "months_ago":
            first = today.replace(day=1)
            for _ in range(1 if name == "last_month" else _number(found["n"])):
                first = (first - _DAY).replace(day=1)
            return first, _end_of_month(first), hours
        case "weekday_of_last_week":
            day = monday + (_index(_WEEKDAYS, get("day")) - 7) * _DAY
            return day, day, hours
        case "last_weekday" | "weekday":
            back = (today.weekday() - _index(_WEEKDAYS, get("day"))) % 7
            if back == 0 and name == "weekday":
                return "ambiguous"  # On a Sunday, "on Sunday" is today or a week ago.
            day = today - (back or 7) * _DAY
            return day, day, hours
        case _:
            return _date(name, get, today)


def _date(name: str, get: Any, today: date) -> Any:
    number, year = int(get("date")), get("year")
    month = int(get("month_number") or 0) or _index(_MONTHS, get("month")) + 1
    if name == "numbers" and number <= 12 and month <= 12 and number != month:
        return "ambiguous"  # 3/4 is a day in March or in April.
    if name == "numbers" and month > 12:
        number, month = month, number
    # Without a year, the last time that this day was.
    for y in [int(year)] if year else [today.year, today.year - 1]:
        try:
            day = date(y, month, number)
        except ValueError:
            continue
        if year or day <= today:
            return day, day, (0, 24)
    return None


def _hours(part: str | None) -> tuple[int, int]:
    if part:
        for hours, words in _PARTS.items():
            if re.fullmatch(words, part, re.IGNORECASE):
                return hours
    return 0, 24


def _index(patterns: tuple[str, ...], word: str | None) -> int:
    return next(i for i, p in enumerate(patterns) if re.fullmatch(p, word or "", re.IGNORECASE))


def _number(word: str) -> int:
    return int(word) if word.isdecimal() else _index(_NUMBERS, word) + 1


def _end_of_month(first: date) -> date:
    return (first + 32 * _DAY).replace(day=1) - _DAY


def between(what: tuple[date, date, tuple[int, int]], zone: ZoneInfo) -> When:
    """The moments of these days in the reader's time zone. The days of a summer time change fit too."""
    first, last, (start, end) = what
    opens = datetime.combine(first, time(start), zone)
    closes = datetime.combine(last + (end // 24) * _DAY, time(end % 24), zone)
    days = [f"{day.day}.{day.month}.{day.year}" for day in dict.fromkeys((first, last))]
    return When(opens.astimezone(UTC), closes.astimezone(UTC), label=" – ".join(days))


async def last_session(
    conn: Connection, reader_id: UUID, book_id: UUID, now: UUID | None, zone: ZoneInfo
) -> When:
    """The reading session before this one, in this book. One that only opened the page is none."""
    row = await (
        await conn.execute(
            "select s.id, s.started_at from reading_sessions s"
            " where s.reader_id = %(reader)s and s.book_id = %(book)s"
            " and s.id is distinct from %(now)s"
            " and (%(now)s::uuid is not null or s.ended_at is not null)"
            " and s.started_at < coalesce("
            "   (select n.started_at from reading_sessions n where n.id = %(now)s), now())"
            " and (s.last_activity_at > s.started_at + interval '1 minute' or exists (select 1"
            "   from reader_events e where e.session_id = s.id and e.author = 'reader'))"
            " order by s.started_at desc limit 1",
            {"reader": reader_id, "book": book_id, "now": now},
        )
    ).fetchone()
    if row is None:
        return When(nowhere=True)
    day = row["started_at"].astimezone(zone)
    return When(session=row["id"], label=f"{day.day}.{day.month}.{day.year}")
