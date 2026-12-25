"""Parse and check one model answer. Nothing reaches the reader before these checks pass.

Sarvam-105B breaks Kannada text when JSON output is enforced (docs/audit.md), so the prompt
asks for a line layout and this module turns it into a strict structure.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import takewhile
from typing import Literal

MAX_ANSWER_CHARS = 2400  # One Bulbul request accepts 2,500 characters.
MIN_QUOTE_CHARS = 8
MAX_NOTE_CHARS = 320

_HEADING = re.compile(r"^\s*(STATUS|ANSWER|CITATIONS|PERSONAL|NAMES):\s*(.*)$")
Status = Literal["answered", "from_memory", "not_in_text", "declined_spoiler"]
_STATUSES = ("answered", "not_in_text", "declined_spoiler")
_CITATION = re.compile(r"^\W*(?:(P\d{1,2})\b[\]\s]*[|:]?)?[\s|]*(.+)$")
_NOTE = re.compile(
    r"^\W*(M\d{1,2})\b[\]\s]*[|:]\s*(?:(same|differs)\s*[|:]\s*)?(.+)$", re.IGNORECASE
)
_SCRIPT = {"en": (0x41, 0x24F), "kn": (0xC80, 0xCFF), "hi": (0x900, 0x97F)}
# Words of the reader belong under PERSONAL, next to the memory that proves them.
_ABOUT_READER = re.compile(
    r"\b(?:as )?you(?:'ve| have| had)? (?:(?:just|already|earlier|previously|once) )?(?:told|said"
    r"|mentioned|noted|asked|wrote|wondered|noticed|liked|enjoyed|prefer\w*|highlighted)\b"
    r"|\byour (?:earlier|previous|last|own) (?:\w+ )?(?:question|note|reflection|thought|idea"
    r"|comment|session|reading)|\blast time\b.{0,20}\byou\b"
    r"|ನೀವು (?:ಹಿಂದೆ|ಈ ಹಿಂದೆ|ಮೊದಲು|ಮೊದಲೇ|ಹೇಳಿದ|ಕೇಳಿದ|ಬರೆದ|ಗಮನಿಸಿದ)|ನಿಮ್ಮ ಹಿಂದಿನ"
    r"|आपने (?:पहले|पिछली|कहा|पूछा|लिखा|बताया)|आपके पिछले|आपकी पिछली",
    re.IGNORECASE,
)
_YOU = re.compile(r"\byou(?:r|rs|'\w+)?\b|ನೀವು|ನಿಮ್ಮ|ನಿಮಗೆ|(?<!\w)आप", re.IGNORECASE)
# The same without a memory: an answer that claims to know the reader from before.
_INVENTED_PAST = re.compile(
    r"\b(?:earlier|previously|before|last time),? you (?:told|said|mentioned|noted|asked|wrote)\b"
    r"|\byou (?:earlier|previously|once) (?:told|said|mentioned|noted|asked|wrote)\b"
    r"|\byou (?:told|said|mentioned|noted|asked|wrote)\b.{0,30}\b(?:earlier|before|last time)\b"
    r"|ನೀವು (?:ಹಿಂದೆ|ಈ ಹಿಂದೆ) (?:ಹೇಳಿದ|ಕೇಳಿದ|ಬರೆದ)|आपने (?:पहले|पिछली बार) (?:कहा|पूछा|लिखा|बताया)",
    re.IGNORECASE,
)
_ABILITY = re.compile(
    r"\byou(?:'ve| have)? (?:(?:now|already|clearly|fully) )?(?:underst(?:and|ood)|know|knew"
    r"|master\w*|learn\w*|struggl\w*|always|usually|tend)\b",
    re.IGNORECASE,
)
_FOLD = str.maketrans({"“": '"', "”": '"', "„": '"', "‘": "'", "’": "'", "—": "-", "–": "-"})


NOTHING_KEPT_ANSWER = {
    "en": "I have nothing about this from your earlier reading.",
    "kn": "ಇದರ ಬಗ್ಗೆ ನಿಮ್ಮ ಹಿಂದಿನ ಓದಿನಿಂದ ನನ್ನ ಬಳಿ ಏನೂ ಇಲ್ಲ.",
    "hi": "इसके बारे में आपकी पिछली पढ़ाई से मेरे पास कुछ नहीं है।",
}
FROM_MEMORY_ANSWER = {
    "en": "This is what I kept from your earlier reading.",
    "kn": "ನಿಮ್ಮ ಹಿಂದಿನ ಓದಿನಿಂದ ನಾನು ನೆನಪಿಟ್ಟಿರುವುದು ಇದು.",
    "hi": "आपकी पिछली पढ़ाई से मुझे यह याद है।",
}


# The model only marks that the book contradicts the reader's claim. This sentence is fixed, so a
# note never holds a statement about the book without a citation.
BOOK_DIFFERS = {
    "en": "The book tells it differently.",
    "kn": "ಪುಸ್ತಕದಲ್ಲಿ ಇದು ಬೇರೆ ರೀತಿಯಲ್ಲಿದೆ.",
    "hi": "किताब में यह बात अलग है।",
}


class InvalidAnswer(ValueError):
    """The reason is written for the model: it goes into the one correction request."""


@dataclass(frozen=True, slots=True)
class CitedQuote:
    ref: str
    quote: str


@dataclass(frozen=True, slots=True)
class PersonalNote:
    """One sentence about the reader, and the memory that proves it."""

    ref: str
    text: str


@dataclass(frozen=True, slots=True)
class CheckedAnswer:
    status: Status
    answer: str
    citations: list[CitedQuote] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    notes: list[PersonalNote] = field(default_factory=list)


def check_answer(
    raw: str,
    sources: dict[str, str],
    language: str,
    memories: frozenset[str] = frozenset(),
    wishes: frozenset[str] = frozenset(),
    claims: frozenset[str] = frozenset(),
    own_words: bool = False,
) -> CheckedAnswer:
    """`memories` holds the refs of the memories that the model was shown, `wishes` the
    preferences among them. `own_words` means that the reader asks what they said before."""
    sections = _sections(raw)
    status = sections["STATUS"].strip().lower()
    names = [n.strip(" .") for n in re.split(r"[,\n]", sections["NAMES"])]
    names = [n for n in names if 1 < len(n) < 60]
    if memories and status == "from_memory":
        # The answer is fixed text, so every sentence about the reader names its memory.
        notes = personal_notes(sections["PERSONAL"], memories, language)[:3]
        if not notes:
            raise InvalidAnswer(
                "No line under PERSONAL was usable. Start each line with the ref of a note, then |."
            )
        return CheckedAnswer("from_memory", FROM_MEMORY_ANSWER[language], [], names, notes)
    own = memories - wishes if own_words and status == "not_in_text" else frozenset()
    if notes := personal_notes(sections["PERSONAL"], own, language)[:3]:
        # The book has no answer to a question about the reader's own words, but a note has.
        return CheckedAnswer("from_memory", FROM_MEMORY_ANSWER[language], [], names, notes)
    answer = re.sub(r"[ \t]+", " ", sections["ANSWER"]).strip()
    if status not in _STATUSES or not answer:
        raise InvalidAnswer("The reply did not follow the required layout.")
    if len(answer) > MAX_ANSWER_CHARS:
        raise InvalidAnswer(f"The answer is longer than {MAX_ANSWER_CHARS} characters.")
    if re.search(r"</?(?:passage|selected|question|memory|wish)\b|\bP\d{1,2}\b\s*\|", answer):
        raise InvalidAnswer("The answer contains layout marks. Write plain sentences only.")
    if script_share(answer, language) < 0.6:
        raise InvalidAnswer("The answer is not in the requested language and script.")
    if (_ABOUT_READER if memories else _INVENTED_PAST).search(answer):
        raise InvalidAnswer(
            "ANSWER contains a claim about the reader. Write there only what the passages say."
        )
    citations = find_citations(sections["CITATIONS"], sources) if status == "answered" else []
    if status == "answered" and not citations:
        raise InvalidAnswer(
            "No citation matched. Copy each quote exactly, word for word, from the named passage."
        )
    said = status in ("answered", "not_in_text")
    # A wish shapes the answer. It is not repeated to the reader.
    cited = bool(citations)
    against = claims if cited else frozenset()
    notes = (
        personal_notes(sections["PERSONAL"], memories - wishes, language, against)[:1]
        if said
        else []
    )
    return CheckedAnswer(status, answer, citations, names, notes)


def _sections(raw: str) -> dict[str, str]:
    """Live replies leave out empty parts, repeat the lists, or put END on the NAMES line."""
    parts: dict[str, list[str]] = {"STATUS": [], "ANSWER": [], "CITATIONS": [], "NAMES": []}
    parts["PERSONAL"] = []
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


def check_prose(text: str, language: str, most: int, names: Sequence[str] = ()) -> str:
    """Rules for a sentence about a book: right script, no layout, nothing about the reader.

    `names` may stand in English letters in any language."""
    text = " ".join(text.split())
    if not 8 <= len(text) <= most:
        raise InvalidAnswer(f"A part is empty or longer than {most} characters.")
    if re.search(r"<|\||\b[MP]\d{1,2}\b", text):
        raise InvalidAnswer("The answer contains layout marks. Write plain sentences only.")
    plain = text
    for name in names:
        plain = plain.replace(name, "")
    if script_share(plain, language) < 0.6:
        raise InvalidAnswer("The answer is not in the requested language and script.")
    if _ABOUT_READER.search(text) or _ABILITY.search(text):
        raise InvalidAnswer("Say nothing about the reader outside PERSONAL.")
    return text


def _about_you(text: str, language: str) -> str:
    """Only what the note says about the reader. An explanation of the book has no proof here."""
    first, *rest = re.split(r"(?<=[.!?।])\s+", text)
    if language == "en" and not _YOU.search(first):
        return ""
    return " ".join([first, *takewhile(_YOU.search, rest)])


def personal_notes(
    block: str,
    memories: frozenset[str],
    language: str,
    claims: frozenset[str] = frozenset(),
) -> list[PersonalNote]:
    """Keep the lines that name a real memory. A line without one is dropped, not repaired.

    `claims` holds the memories that the quoted passages can contradict.
    """
    notes: list[PersonalNote] = []
    for line in block.splitlines():
        match = _NOTE.match(line.strip())
        if not match or match[1] not in memories or match[1] in {n.ref for n in notes}:
            continue
        text = _about_you(" ".join(match[3].split()), language)
        if (
            8 <= len(text) <= MAX_NOTE_CHARS
            and script_share(text, language) >= 0.6
            and not re.search(r"<|\b[MP]\d{1,2}\b", text)
            and not _ABILITY.search(text)
        ):
            if match[1] in claims and (match[2] or "").lower() == "differs":
                text = f"{text} {BOOK_DIFFERS[language]}"
            notes.append(PersonalNote(match[1], text))
    return notes


def find_citations(block: str, sources: dict[str, str]) -> list[CitedQuote]:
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


def locate_quote(quote: str, source: str, min_chars: int = MIN_QUOTE_CHARS) -> str | None:
    """Return the source's own characters for this quote, or None when it is not there.

    Only the words and their order count. A model often drops the marks of a dialogue:
    "Come back, said the cook" for "“Come back!” said the cook".
    """
    wanted = _fold(quote)[0].strip()
    if len(wanted) < min_chars:
        return None
    folded, positions = _fold(source)
    start = folded.find(wanted)
    if start < 0:
        return None
    return source[positions[start] : positions[start + len(wanted) - 1] + 1]


def _fold(text: str) -> tuple[str, list[int]]:
    """Lower case, one space for all marks and spaces, and where each character came from."""
    plain = text.translate(_FOLD)
    folded: list[str] = []
    positions: list[int] = []
    for index, char in enumerate(plain):
        inside = plain[index - 1 : index].isalnum() and plain[index + 1 : index + 2].isalnum()
        if char.isspace() or (
            unicodedata.category(char)[0] in "PS" and not (char == "'" and inside)
        ):
            if folded and folded[-1] != " ":
                folded.append(" ")
                positions.append(index)
            continue
        lowered = char.lower()
        folded.append(lowered if len(lowered) == 1 else char)
        positions.append(index)
    return "".join(folded), positions


def script_share(text: str, language: str) -> float:
    letters = [c for c in text if c.isalpha() or 0x900 <= ord(c) <= 0xDFF]
    if not letters:
        return 0.0
    low, high = _SCRIPT[language]
    return sum(low <= ord(c) <= high for c in letters) / len(letters)


def repeats_memory(answer: str, memories: list[str], known: str) -> bool:
    """Whether the answer copies four words in a row from a memory, with two that the book has not.

    The saved answer must stay free of the reader's words, because a deleted memory must be gone.
    """

    def words(text: str) -> list[str]:
        return re.findall(r"[\w']+", text.lower())

    book = set(words(known))
    said = f" {' '.join(words(answer))} "
    for memory in memories:
        own = words(memory)
        for i in range(len(own) - 3):
            run = own[i : i + 4]
            new = {w for w in run if len(w) > 2 and w not in book}
            if len(new) > 1 and f" {' '.join(run)} " in said:
                return True
    return False


def latin_names(text: str) -> list[str]:
    """Capitalised words that do not start a sentence: the names an English answer uses."""
    names = re.findall(r"(?<=[a-z,;:] )((?:[A-Z][a-z]+)(?: [A-Z][a-z]+)*)", text)
    return sorted(set(names))
