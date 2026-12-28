"""The words of a briefing around the scene: plain code, no model, no cost.

The same facts always give the same briefing. So it can be thrown away and built again when the
place, the plan or a memory changes, and the paid scene stays as it is.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Any
from uuid import UUID

from mitro.companion.plan import ONES, TENS, WORDS_PER_MINUTE, plan_text
from mitro.languages import LANGUAGES, texts

# Bulbul speaks about this many characters in a second. scripts/companion_eval.py measured it for
# English, Kannada and Hindi.
CHARS_PER_SECOND = {code: spec.chars_per_second for code, spec in LANGUAGES.items()}
MAX_SECONDS = 34.0
LONG_ABSENCE_DAYS = 7
_LINE_CHARS = 200

_PLACE = texts("place")
_SHORT_PLACE = texts("short_place")
# After a long time away: a welcome, and no word about how long it was.
_BACK = texts("back")
_LINE = texts("line")
_CHAPTER = texts("chapter")
_PERCENT = texts("percent")
_PLAN = texts("time")
_SHARE_FROM = (0.6, 0.42, 0.29, 0.2, 0.0)
_SHARE = texts("share")


@dataclass(frozen=True, slots=True)
class Facts:
    """All that a briefing may say. Each value comes from the database, for one reader."""

    title: str
    seq: int
    furthest: int
    days_away: int
    chapter_title: str
    chapter: int
    chapters: int
    passages: int
    words_left: int  # In this chapter, after the place.
    minutes: int  # What the reader set for a day.
    pace: int = WORDS_PER_MINUTE  # The words that the reader reads in a minute.
    plan: dict[str, Any] | None = None  # What the reader asked for today.
    scene: dict[str, Any] | None = None  # {scene, quotes, question}: checked by `check_brief`.
    ask: bool = True  # False when the reader heard this question on an earlier day.
    line: dict[str, Any] | None = None  # {seq, quote}: the words at the place, for no scene.
    note: dict[str, Any] | None = None  # {id, said}: a memory in the reader's own words.
    plan_left: dict[str, int] | None = None  # {minutes, words}: the rest of a plan that began.
    chapter_words: int = 0  # In the whole chapter.


def build(facts: Facts, language: str) -> tuple[list[dict[str, Any]], UUID | None]:
    """The parts in spoken order, and the memory that they use."""
    parts = [_place(facts, language)]
    if facts.scene:
        quotes = facts.scene["quotes"]
        parts.append(_part("scene", facts.scene["scene"], {"quotes": quotes}))
    elif facts.line:
        text = _LINE[language].format(quote=facts.line["quote"])
        text = re.sub(r"“(“.*)”$", r"\1", text, flags=re.S)  # The book brings its own marks.
        parts.append(_part("line", text, {"quotes": [facts.line]}))
    if facts.note:
        parts.append(_part("memory", facts.note["said"], {"memory_id": str(facts.note["id"])}))
    asks = facts.scene is not None and facts.ask
    if not (facts.note and asks):
        parts.append(_progress(facts, language))
    if asks:
        assert facts.scene is not None
        parts.append(_part("question", facts.scene["question"], None))
    parts.append(_time(facts, language))
    parts = _fit(parts, facts, language)
    used = facts.note is not None and any(p["kind"] == "memory" for p in parts)
    return parts, facts.note["id"] if facts.note and used else None


def _part(kind: str, text: str, evidence: dict[str, Any] | None) -> dict[str, Any]:
    return {"kind": kind, "text": text, "evidence": evidence}


def _fit(parts: list[dict[str, Any]], facts: Facts, language: str) -> list[dict[str, Any]]:
    """Too long to listen to: the numbers go first, then half of the scene, then the chapter's
    name, then the reminder. A scene that is still too long gives its place to the book's line."""
    if spoken_seconds(parts, language) > MAX_SECONDS:
        parts = [p for p in parts if p["kind"] != "progress"]
    if spoken_seconds(parts, language) > MAX_SECONDS:
        parts = [_shorter(p) if p["kind"] == "scene" else p for p in parts]
    if spoken_seconds(parts, language) > MAX_SECONDS:
        parts = [{**parts[0], "text": _SHORT_PLACE[language].format(title=facts.title)}, *parts[1:]]
    if spoken_seconds(parts, language) > MAX_SECONDS:
        parts = [p for p in parts if p["kind"] != "memory"]
    if spoken_seconds(parts, language) > MAX_SECONDS and facts.scene and facts.line:
        plain, _ = build(replace(facts, scene=None, note=None), language)
        parts = [p for p in plain if p["kind"] != "progress"]
    return parts


def sentences(text: str) -> list[str]:
    """ "Mr. Darcy left. She laughed." has two sentences, not three."""
    whole = _SHORT_WORD.sub("\\1\0", text.strip())
    return [s.replace("\0", ".") for s in re.split(r"(?<=[.!?।])\s+", whole)]


_SHORT_WORD = re.compile(
    r"\b(Mr|Mrs|Ms|Dr|St|Prof|Rev|Capt|Col|[A-Z]|डॉ|ಡಾ|డా|டா|ഡോ|ডা|ডঃ|ડૉ|ਡਾ|ଡା|ଡଃ)\.(?=\s)"
)


def _shorter(part: dict[str, Any]) -> dict[str, Any]:
    """The first sentence of the scene. Its quotation comes first when each sentence has one."""
    said = sentences(part["text"])
    quotes = part["evidence"]["quotes"]
    if len(said) == len(quotes):
        quotes = quotes[:1]
    return _part("scene", said[0], {"quotes": quotes})


def place_and_time(facts: Facts, language: str) -> str:
    """Two sentences for a short message: where the reader stopped, and how far their time goes."""
    place = _place(replace(facts, days_away=0), language)
    return f"{place['text']} {_time(facts, language)['text']}"


def _place(facts: Facts, language: str) -> dict[str, Any]:
    chapter = spoken_title(facts.chapter_title)
    wording = _BACK if facts.days_away >= LONG_ABSENCE_DAYS else _PLACE
    text = wording[language].format(title=facts.title, chapter=chapter)
    if facts.seq > facts.furthest:
        text = _SHORT_PLACE[language].format(title=facts.title)
    if chapter.lower().startswith("chapter"):
        text = text.replace("the chapter Chapter", "Chapter").replace("the chapter CH", "CH")
    return _part("place", text, {"chapter_title": facts.chapter_title, "seq": facts.seq})


def _progress(facts: Facts, language: str) -> dict[str, Any]:
    percent = round(100 * facts.furthest / facts.passages)
    text = _CHAPTER[language].format(chapter=facts.chapter, chapters=facts.chapters)
    if 1 <= percent < 100:
        text += _PERCENT[language].format(percent=percent)
    evidence = {"chapter": facts.chapter, "chapters": facts.chapters, "percent": percent}
    return _part("progress", text, evidence)


def _time(facts: Facts, language: str) -> dict[str, Any]:
    """How far the time of the reader goes. It names no title and nothing that comes later."""
    left = facts.words_left
    if facts.plan:
        minutes = facts.plan["minutes"]
        text = plan_text({**facts.plan, **(facts.plan_left or {})}, language)
    else:
        minutes = facts.minutes
        budget = minutes * facts.pace
        last = facts.chapter == facts.chapters
        share = ""
        if left == 0 and not last:
            way = "next"
        elif left > 1.15 * budget:
            way = "part"
            at = next(i for i, least in enumerate(_SHARE_FROM) if budget / left >= least)
            share = _SHARE[language][at]
        elif last:
            way = "book"
        else:
            way = "more" if budget - left >= 5 * facts.pace else "finish"
        text = _PLAN[language][way].format(
            k=max(2, round(left / facts.pace)), m=minutes, share=share
        )
    asked = facts.plan is not None
    return _part("plan", text, {"minutes": minutes, "words_left": left, "asked": asked})


def line_at(seq: int, content: str) -> dict[str, Any]:
    """The first whole sentences of a passage, or its first words. Always an exact quotation."""
    text = content.strip()
    ends = [m.end() for m in re.finditer(r"[.!?][\"”’']?(?=\s|$)", text) if m.end() <= _LINE_CHARS]
    # "Mr." alone is not a sentence worth hearing.
    if ends and ends[-1] >= 30:
        return {"seq": seq, "quote": text[: ends[-1]]}
    if len(text) <= _LINE_CHARS:
        return {"seq": seq, "quote": text}
    return {"seq": seq, "quote": text[: text.rfind(" ", 0, _LINE_CHARS)].rstrip(" ,;:—-")}


_ORDINALS = "first second third fourth fifth sixth seventh eighth ninth".split()


def spoken_title(title: str) -> str:
    """ "CHAPTER II. The Pool of Tears" is read aloud as "The Pool of Tears"."""
    # "Twenty-One" is one number. A part of it is never left over as a title.
    number = rf"(?>(?:{'|'.join(TENS)})[\s-]+(?:{'|'.join([*ONES, *_ORDINALS])})\b|the\s+\w+|\w+)"
    short = re.sub(rf"^\s*chapter\s+{number}[.:\s—-]+(?=\S)", "", title, flags=re.I)
    return short.strip(" .") or title


def spoken_seconds(parts: list[dict[str, Any]], language: str) -> float:
    return len(spoken_text(parts)) / CHARS_PER_SECOND[language]


def spoken_text(parts: list[dict[str, Any]]) -> str:
    return " ".join(p["text"] for p in parts)
