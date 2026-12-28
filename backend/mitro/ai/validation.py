"""Parse and check one model answer. Nothing reaches the reader before these checks pass.

Sarvam-105B breaks Kannada text when JSON output is enforced (docs/audit.md), so the prompt
asks for a line layout and this module turns it into a strict structure.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Literal

from mitro.languages import LANGUAGES, texts

MAX_ANSWER_CHARS = 2400  # One Bulbul request accepts 2,500 characters.
MIN_QUOTE_CHARS = 8
MIN_RUN_WORDS = 6  # Words in a row that a joined quote must share with its source.

_HEADING = re.compile(r"^\s*(STATUS|ANSWER|CITATIONS|NAMES|NOTES):\s*(.*)$")
Status = Literal["answered", "from_memory", "not_in_text", "declined_spoiler"]
_STATUSES = ("answered", "not_in_text", "declined_spoiler")
_CITATION = re.compile(r"^\W*(?:(P\d{1,2})\b[\]\s]*[|:]?)?[\s|]*(.+)$")
_SCRIPT = {code: spec.block for code, spec in LANGUAGES.items()}
# The model writes nothing about the reader. The app shows the reader their own words.
_ABOUT_READER = re.compile(
    r"\b(?:as )?you(?:'ve| have| had)? (?:(?:just|already|earlier|previously|once) )?(?:told|said"
    r"|mentioned|noted|asked|wrote|wondered|noticed|liked|enjoyed|prefer\w*|highlighted)\b"
    r"|\byour (?:earlier|previous|last|own) (?:\w+ )?(?:question|note|reflection|thought|idea"
    r"|comment|session|reading)|\blast time\b.{0,20}\byou\b"
    r"|ನೀವು (?:ಹಿಂದೆ|ಈ ಹಿಂದೆ|ಮೊದಲು|ಮೊದಲೇ|ಹೇಳಿದ|ಕೇಳಿದ|ಬರೆದ|ಗಮನಿಸಿದ)|ನಿಮ್ಮ ಹಿಂದಿನ"
    r"|आपने (?:पहले|पिछली|कहा|पूछा|लिखा|बताया)|आपके पिछले|आपकी पिछली",
    re.IGNORECASE,
)
# The same without a memory: an answer that claims to know the reader from before.
_INVENTED_PAST = re.compile(
    r"\b(?:earlier|previously|before|last time),? you (?:told|said|mentioned|noted|asked|wrote)\b"
    r"|\byou (?:earlier|previously|once) (?:told|said|mentioned|noted|asked|wrote)\b"
    r"|\byou (?:told|said|mentioned|noted|asked|wrote)\b.{0,30}\b(?:earlier|before|last time)\b"
    r"|ನೀವು (?:ಹಿಂದೆ|ಈ ಹಿಂದೆ) (?:ಹೇಳಿದ|ಕೇಳಿದ|ಬರೆದ)|आपने (?:पहले|पिछली बार) (?:कहा|पूछा|लिखा|बताया)"
    # "Yes, you wrote about her": the object stands between "you" and the verb.
    r"|\byes,? you(?:'ve| have)? (?:told|said|mentioned|noted|asked|written|wrote)\b"
    r"|\byes,? you did (?:tell|say|mention|note|ask|write)\b"
    # Not "the word that you asked about": that is this question.
    r"|ನೀವು [^,.?!]{0,60}(?:ಬರೆ|ಹೇಳಿ|ಬರ್|ಪ್ರಸ್ತಾಪಿಸಿ)\S*(?:ದ್ದೀರಿ|ದ್ದಿರಿ|ದ್ದೀರ|ದ್ರಿ|ದಿರಿ)"
    r"|ಹೌದು,? ನೀವು [^,.?!]{0,60}ಕೇಳಿ\S*(?:ದ್ದೀರಿ|ದ್ದಿರಿ|ದ್ದೀರ|ದ್ರಿ|ದಿರಿ)"
    r"|(?:आपने|आप ने) (?:(?!जो |जिस|ने |कि )[^,.?!।]){0,60}(?:लिखा|लिखी|कहा|कही|पूछा|पूछी|बताया|बताई)"
    r" (?:था|थी|थे)"
    r"|(?:हाँ|हां|जी),? (?:आपने|आप ने) [^,.?!।]{0,60}(?:लिखा|कहा|पूछा|बताया) (?:है|हैं)"
    r"|(?:आपने|आप ने) [^,.?!।]{0,60}(?:ज़िक्र|जिक्र|सवाल) किया (?:था|है)",
    re.IGNORECASE,
)
_ABILITY = re.compile(
    r"\byou(?:'ve| have)? (?:(?:now|already|clearly|fully) )?(?:underst(?:and|ood)|know|knew"
    r"|master\w*|learn\w*|struggl\w*|always|usually|tend)\b",
    re.IGNORECASE,
)
APOSTROPHES = "['’‘ʼ]"  # A book prints one of these, and a keyboard writes another one.
_FOLD = str.maketrans({"“": '"', "”": '"', "„": '"', "‘": "'", "’": "'", "—": "-", "–": "-"})


NOTHING_READ_ANSWER = texts("nothing_read")
NOTHING_KEPT_ANSWER = texts("nothing_kept")
WHICH_DAY_ANSWER = texts("which_day")
FROM_MEMORY_ANSWER = texts("from_memory")
NOT_IN_TEXT_ANSWER = texts("not_in_text")


class InvalidAnswer(ValueError):
    """The reason is written for the model: it goes into the one correction request. The code is
    for the statistics, and for the steps that depend on what was wrong."""

    def __init__(self, reason: str, code: str = "invalid") -> None:
        super().__init__(reason)
        self.code = code


@dataclass(frozen=True, slots=True)
class CitedQuote:
    ref: str
    quote: str


@dataclass(frozen=True, slots=True)
class CheckedAnswer:
    status: Status
    answer: str
    citations: list[CitedQuote] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    fitting: list[str] | None = None  # Refs of the notes that belong to it. None: no verdict.


def check_answer(
    raw: str,
    sources: dict[str, str],
    language: str,
    memories: bool = False,
    notes: bool = False,
    translation: bool = False,
) -> CheckedAnswer:
    """`memories` means that the model was shown wishes or notes of the reader, `notes` that it was
    shown notes. Then the reply also says for each note whether it belongs to the question.
    `translation` means that the answer is the selected text of the book in another language."""
    sections = _sections(raw)
    status = sections["STATUS"].strip().lower()
    names = [n.strip(" .") for n in re.split(r"[,\n]", sections["NAMES"])]
    names = [n for n in names if 1 < len(n) < 60]
    fits = fitting(sections["NOTES"]) if notes else []
    if status == "from_memory" and not notes:
        raise InvalidAnswer(
            "The app keeps nothing about this from the reader. Use not_in_text.", "nothing_kept"
        )
    if status == "from_memory":
        return CheckedAnswer("from_memory", FROM_MEMORY_ANSWER[language], [], names, fits)
    answer = re.sub(r"[ \t]+", " ", sections["ANSWER"]).strip()
    # In a line of the book, "you said" is a character who speaks to another one.
    own = "" if translation else _without_quotations(answer, sources)
    claims = _INVENTED_PAST.search(own) or (memories and _ABOUT_READER.search(own))
    if status == "not_in_text" and not claims:
        # Nothing proves the words of such a reply: "it is not stated, but she dies at the end".
        return CheckedAnswer(status, NOT_IN_TEXT_ANSWER[language], [], [], fits)
    if status not in _STATUSES or not answer:
        raise InvalidAnswer("The reply did not follow the required layout.", "bad_layout")
    if len(answer) > MAX_ANSWER_CHARS:
        raise InvalidAnswer(f"The answer is longer than {MAX_ANSWER_CHARS} characters.", "too_long")
    if re.search(r"</?(?:passage|selected|question|memory|note|wish)\b|\bP\d{1,2}\b\s*\|", answer):
        raise InvalidAnswer(
            "The answer contains layout marks. Write plain sentences only.", "layout_marks"
        )
    if script_share(answer, language) < 0.6:
        raise InvalidAnswer(
            "The answer is not in the requested language and script.", "wrong_language"
        )
    if claims:
        raise InvalidAnswer(
            "ANSWER contains a claim about the reader. Write there only what the passages say.",
            "claim_about_reader",
        )
    citations = find_citations(sections["CITATIONS"], sources) if status == "answered" else []
    if status == "answered" and not citations:
        raise InvalidAnswer(
            "No citation matched. Copy each quote exactly, word for word, from the named passage.",
            "no_valid_citation",
        )
    return CheckedAnswer(status, answer, citations, names, fits)


def saved_answer(payload: dict[str, Any]) -> str:
    """The text of a saved answer. An older "not in the text" still holds the words of the model."""
    language, answer = payload["answer_language"], payload["answer"]
    fixed = (NOT_IN_TEXT_ANSWER, NOTHING_KEPT_ANSWER, NOTHING_READ_ANSWER, WHICH_DAY_ANSWER)
    plain = re.sub(r" \([\d. –]+\)$", "", answer)  # The days that the question named.
    if payload["status"] == "not_in_text" and plain not in [text[language] for text in fixed]:
        return NOT_IN_TEXT_ANSWER[language]
    return answer


def _without_quotations(answer: str, sources: dict[str, str]) -> str:
    """The words of the model itself. A quotation that the book does not have stays."""

    def keep(match: re.Match[str]) -> str:
        real = any(locate_quote(match[1], source) for source in sources.values())
        return '""' if real else match[0]

    return re.sub(r"[“\"]([^“”\"]+)[”\"]", keep, answer)


def fitting(text: str) -> list[str] | None:
    """The refs of the notes with the verdict YES, or None when no line has a verdict."""
    verdict = r"^\W*(M\d{1,2})\b.*\b(YES|NO)\W*(?:\([^)\n]*\)\W*)?$"
    found = {ref.upper(): said.upper() for ref, said in re.findall(verdict, text, re.M | re.I)}
    return [ref for ref, said in found.items() if said == "YES"] if found else None


def _sections(raw: str) -> dict[str, str]:
    """Live replies leave out empty parts, repeat the lists, or put END on the NAMES line."""
    parts: dict[str, list[str]] = {"STATUS": [], "ANSWER": [], "CITATIONS": [], "NAMES": []}
    parts["NOTES"] = []
    current: list[str] | None = None
    for line in raw.strip().splitlines():
        text = re.sub(r"(^|\s)END\s*$", "", line)
        if heading := _HEADING.match(text):
            current = parts[heading[1]]
            if current and heading[1] in ("STATUS", "ANSWER"):
                raise InvalidAnswer("The reply did not follow the required layout.", "bad_layout")
            current.append(heading[2])
        elif current is not None:
            current.append(text)
        elif text.strip():
            raise InvalidAnswer("The reply did not follow the required layout.", "bad_layout")
        if text != line:
            current = []  # Text after END belongs to no part.
    return {name: "\n".join(lines) for name, lines in parts.items()}


def check_prose(text: str, language: str, most: int, names: Sequence[str] = ()) -> str:
    """Rules for a sentence about a book: right script, no layout, nothing about the reader.

    `names` may stand in English letters in any language."""
    text = " ".join(text.split())
    if not 8 <= len(text) <= most:
        raise InvalidAnswer(f"A part is empty or longer than {most} characters.", "too_long")
    if re.search(r"<|\||\b[MP]\d{1,2}\b", text):
        raise InvalidAnswer(
            "The answer contains layout marks. Write plain sentences only.", "layout_marks"
        )
    plain = text
    for name in names:
        plain = plain.replace(name, "")
    if script_share(plain, language) < 0.6:
        raise InvalidAnswer(
            "The answer is not in the requested language and script.", "wrong_language"
        )
    if _ABOUT_READER.search(text) or _ABILITY.search(text):
        raise InvalidAnswer("Say nothing about the reader.", "claim_about_reader")
    return text


def find_citations(block: str, sources: dict[str, str]) -> list[CitedQuote]:
    found: list[CitedQuote] = []
    # Past the reader's place, a source is only the selected words. They can be one short word.
    shortest = {ref: min(MIN_QUOTE_CHARS, len(_fold(s)[0].strip())) for ref, s in sources.items()}
    for line in block.splitlines():
        match = _CITATION.match(re.sub(r"<[^>]*>", " ", line).strip())
        if not match:
            continue
        named = match[1]
        for piece in sorted(re.split(r"\.{3}|…", match[2]), key=len, reverse=True):
            # The words decide. A real quote under a wrong or missing ref goes to its passage.
            order = sorted(sources, key=lambda ref: ref != named)
            hits = ((r, locate_quote(piece, sources[r], max(1, shortest[r]))) for r in order)
            hit = next(((r, q) for r, q in hits if q), None)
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


_NEGATION = re.compile(
    r"^(?:no|not|nor|never|none|nothing|without|cannot|hardly|nahi|nahin|mat|illa|alla|beda)$|n't$"
    r"|ಲ್ಲ|ಬೇಡ|ಬಾರದ|^(?:नहीं|नही|मत|न|ना|बिना)$"
)


def locate_joined(quote: str, source: str) -> str | None:
    """The longest true part of a quote that skips words of the source between its pieces.

    The words must keep their order. An invented word, or a skipped "not", is refused.
    """
    wanted, said = _fold(quote)[0].split(), _fold(source)[0].split()
    at = 0
    for word in wanted:
        start = at
        while at < len(said) and said[at] != word:
            at += 1
        if at == len(said) or (start and any(map(_NEGATION.search, said[start:at]))):
            return None
        at += 1
    if not wanted or any(map(_NEGATION.search, said[: said.index(wanted[0])])):
        return None
    run = SequenceMatcher(None, wanted, said, autojunk=False).find_longest_match()
    if run.size < MIN_RUN_WORDS:
        return None
    return locate_quote(" ".join(wanted[run.a : run.a + run.size]), source)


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


def names_only_in(names: list[str], notes: list[str], known: str) -> list[str]:
    """The names that a note has and that nothing else has. A friend of the reader is not in the
    book."""

    def has(text: str, name: str) -> bool:
        name = one_apostrophe(name)
        return bool(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE))

    known = one_apostrophe(known)
    said = one_apostrophe("\n".join(notes))
    return [n for n in names if has(said, n) and not has(known, n)]


def one_apostrophe(text: str) -> str:
    return re.sub(APOSTROPHES, "'", text)


_LATIN = [chr(code) for code in range(0x41, 0x250)]
_UPPER = "".join(filter(str.isupper, _LATIN))
_LOWER = "".join(filter(str.islower, _LATIN))
_NAME = rf"[{_UPPER}](?:{APOSTROPHES}[{_UPPER}])?[{_LOWER}]+"  # Alice, Éponine, O'Brien


def latin_names(text: str) -> list[str]:
    """Capitalised words that do not start a sentence: the names an English answer uses."""
    names = re.findall(rf"(?<=[{_LOWER},;:] )({_NAME}(?: {_NAME})*)", text)
    return sorted(set(names))
