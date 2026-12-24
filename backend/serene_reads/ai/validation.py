"""Parse and check one model answer. Nothing reaches the reader before these checks pass.

Sarvam-105B breaks Kannada text when JSON output is enforced (docs/audit.md), so the prompt
asks for a line layout and this module turns it into a strict structure.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

MAX_ANSWER_CHARS = 2400  # One Bulbul request accepts 2,500 characters.
MIN_QUOTE_CHARS = 8

_HEADING = re.compile(r"^\s*(STATUS|ANSWER|CITATIONS|NAMES):\s*(.*)$")
_STATUSES = ("answered", "not_in_text", "declined_spoiler")
_CITATION = re.compile(r"^\W*(?:(P\d{1,2})\b[\]\s]*[|:]?)?[\s|]*(.+)$")
_SCRIPT = {"en": (0x41, 0x24F), "kn": (0xC80, 0xCFF), "hi": (0x900, 0x97F)}
_FOLD = str.maketrans({"“": '"', "”": '"', "„": '"', "‘": "'", "’": "'", "—": "-", "–": "-"})


class InvalidAnswer(ValueError):
    """The reason is written for the model: it goes into the one correction request."""


@dataclass(frozen=True, slots=True)
class CitedQuote:
    ref: str
    quote: str


@dataclass(frozen=True, slots=True)
class CheckedAnswer:
    status: Literal["answered", "not_in_text", "declined_spoiler"]
    answer: str
    citations: list[CitedQuote] = field(default_factory=list)
    names: list[str] = field(default_factory=list)


def check_answer(raw: str, sources: dict[str, str], language: str) -> CheckedAnswer:
    sections = _sections(raw)
    status = sections["STATUS"].strip().lower()
    answer = re.sub(r"[ \t]+", " ", sections["ANSWER"]).strip()
    if status not in _STATUSES or not answer:
        raise InvalidAnswer("The reply did not follow the required layout.")
    if len(answer) > MAX_ANSWER_CHARS:
        raise InvalidAnswer(f"The answer is longer than {MAX_ANSWER_CHARS} characters.")
    if re.search(r"</?(?:passage|selected|question)\b|\bP\d{1,2}\b\s*\|", answer):
        raise InvalidAnswer("The answer contains layout marks. Write plain sentences only.")
    if _script_share(answer, language) < 0.6:
        raise InvalidAnswer("The answer is not in the requested language and script.")
    citations = _citations(sections["CITATIONS"], sources) if status == "answered" else []
    if status == "answered" and not citations:
        raise InvalidAnswer(
            "No citation matched. Copy each quote exactly, word for word, from the named passage."
        )
    names = [n.strip(" .") for n in re.split(r"[,\n]", sections["NAMES"])]
    return CheckedAnswer(status, answer, citations, [n for n in names if 1 < len(n) < 60])


def _sections(raw: str) -> dict[str, str]:
    """Live replies leave out empty parts, repeat the lists, or put END on the NAMES line."""
    parts: dict[str, list[str]] = {"STATUS": [], "ANSWER": [], "CITATIONS": [], "NAMES": []}
    current: list[str] | None = None
    for line in raw.strip().splitlines():
        text = re.sub(r"(^|\s)END\s*$", "", line)
        if heading := _HEADING.match(text):
            current = parts[heading[1]]
            if current and heading[1] in ("STATUS", "ANSWER"):
                raise InvalidAnswer("The reply did not follow the required layout.")
            current.append(heading[2])
        elif current is not None:
            current.append(text)
        elif text.strip():
            raise InvalidAnswer("The reply did not follow the required layout.")
        if text != line:
            current = []  # Text after END belongs to no part.
    return {name: "\n".join(lines) for name, lines in parts.items()}


def _citations(block: str, sources: dict[str, str]) -> list[CitedQuote]:
    found: list[CitedQuote] = []
    for line in block.splitlines():
        match = _CITATION.match(re.sub(r"<[^>]*>", " ", line).strip())
        if not match:
            continue
        named = match[1]
        for piece in sorted(re.split(r"\.{3}|…", match[2]), key=len, reverse=True):
            # The words decide. A real quote under a wrong or missing ref goes to its passage.
            order = sorted(sources, key=lambda ref: ref != named)
            hit = next(((r, q) for r in order if (q := locate_quote(piece, sources[r]))), None)
            if hit:
                cited = CitedQuote(*hit)
                if cited not in found:
                    found.append(cited)
                break
    return found[:3]


def locate_quote(quote: str, source: str) -> str | None:
    """Return the source's own characters for this quote, or None when it is not there."""
    wanted = " ".join(quote.translate(_FOLD).split()).strip("\"' .,;:!?-").lower()
    if len(wanted) < MIN_QUOTE_CHARS:
        return None
    folded: list[str] = []
    positions: list[int] = []
    for index, char in enumerate(source.translate(_FOLD)):
        if char.isspace():
            if folded and folded[-1] != " ":
                folded.append(" ")
                positions.append(index)
            continue
        lowered = char.lower()
        folded.append(lowered if len(lowered) == 1 else char)
        positions.append(index)
    start = "".join(folded).find(wanted)
    if start < 0:
        return None
    return source[positions[start] : positions[start + len(wanted) - 1] + 1]


def _script_share(text: str, language: str) -> float:
    letters = [c for c in text if c.isalpha() or 0x900 <= ord(c) <= 0xDFF]
    if not letters:
        return 0.0
    low, high = _SCRIPT[language]
    return sum(low <= ord(c) <= high for c in letters) / len(letters)


def latin_names(text: str) -> list[str]:
    """Capitalised words that do not start a sentence: the names an English answer uses."""
    names = re.findall(r"(?<=[a-z,;:] )((?:[A-Z][a-z]+)(?: [A-Z][a-z]+)*)", text)
    return sorted(set(names))
