"""Text helpers shared by the three formats, and the plain text parser."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import replace

from mitro.ingestion.model import Block, IngestionError, Kind, ParsedBook, ParsedChapter
from mitro.languages import LANGUAGES

MAX_PASSAGE_CHARS = 1800

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufeff\u00ad]")
_SPACES = re.compile(r"[ \t\u00a0\u2000-\u200a]+")
_SENTENCE_END = re.compile(r"(?<=[.!?।])[\"'”’)\]]*\s+")
_BREAK = re.compile(r"^[\s*·•.\-–—_~#⁂]+$")
_NUMBER = r"(?:[IVXLCDM]+|\d+|[A-Z][A-Za-z]+(?:-[A-Za-z]+)?)"
CHAPTER_HEADING = re.compile(
    rf"^(?:(?:CHAPTER|Chapter|BOOK|Book|PART|Part|LETTER|Letter|STAVE|Stave)\s+{_NUMBER}\b.{{0,80}}"
    r"|[IVXLC]{1,7}\.\s+[A-Z][A-Z\s'’,.\-]{3,80}"
    r"|(?:PROLOGUE|Prologue|EPILOGUE|Epilogue|PREFACE|Preface|INTRODUCTION|Introduction)\.?)$"
)
_GUTENBERG_START = re.compile(r"^\*\*\* ?START OF TH(?:E|IS) PROJECT GUTENBERG.*$", re.M)
_GUTENBERG_END = re.compile(r"^\*\*\* ?END OF TH(?:E|IS) PROJECT GUTENBERG.*$", re.M)


def clean(text: str) -> str:
    """Remove layout noise and keep every visible character of the source."""
    text = unicodedata.normalize("NFC", text)
    text = _CONTROL.sub("", text)
    return _SPACES.sub(" ", text).strip()


def classify(text: str, *, verse: bool = False) -> Kind:
    if _BREAK.match(text):
        return "break"
    return "verse" if verse else "text"


def split_long(block: Block) -> list[Block]:
    """Cut an over-long paragraph at sentence ends. The parts join back to the same text."""
    if len(block.text) <= MAX_PASSAGE_CHARS:
        return [block]
    pieces: list[str] = []
    current = ""
    for space, sentence in _hard_wrap(_SENTENCE_END.split(block.text), block.text):
        if current and len(current) + 1 + len(sentence) > MAX_PASSAGE_CHARS:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current}{space}{sentence}" if current else sentence
    pieces.append(current)
    return [
        replace(block, text=piece, location={**block.location, "part": index})
        for index, piece in enumerate(pieces, start=1)
    ]


def _hard_wrap(sentences: list[str], original: str) -> list[tuple[str, str]]:
    """Each sentence, with the space or the line break of a verse that stands before it."""
    # re.split drops closing quotes that the separator matched; rebuild from the original.
    result: list[str] = []
    spaces: list[str] = []
    cursor = 0
    for index, sentence in enumerate(sentences):
        start = original.index(sentence, cursor)
        if index and start > cursor:
            result[-1] = (result[-1] + original[cursor:start]).rstrip()
        spaces.append("\n" if "\n" in original[cursor:start] else " ")
        cursor = start + len(sentence)
        result.append(sentence)
    wrapped: list[tuple[str, str]] = []
    for space, sentence in zip(spaces, result, strict=True):
        while len(sentence) > MAX_PASSAGE_CHARS:
            cut = sentence.rfind("\n", 1, MAX_PASSAGE_CHARS)
            cut = cut if cut > 0 else sentence.rfind(" ", 1, MAX_PASSAGE_CHARS)
            cut = cut if cut > 0 else MAX_PASSAGE_CHARS
            wrapped.append((space, sentence[:cut].rstrip()))
            space = "\n" if sentence[cut] == "\n" else " "
            sentence = sentence[cut:].lstrip()
        if sentence:
            wrapped.append((space, sentence))
    return wrapped


def decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16", errors="strict")
        except UnicodeDecodeError as error:
            raise IngestionError(
                "not_text", "This text file is damaged and cannot be read."
            ) from error
    if b"\x00" in data[:4096]:
        raise IngestionError("not_text", "This file is not plain text.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def parse_txt(data: bytes, filename: str) -> ParsedBook:
    raw = decode(data).replace("\r\n", "\n").replace("\r", "\n")
    header, body, first_line = _strip_gutenberg(raw)
    title = _header_field(header, "Title") or _stem(filename)
    chapters: list[ParsedChapter] = [ParsedChapter(title="Beginning")]
    lines = body.split("\n")
    index = 0
    while index < len(lines):
        if not lines[index].strip():
            index += 1
            continue
        start = index
        while index < len(lines) and lines[index].strip():
            index += 1
        paragraph = lines[start:index]
        location = {"line_start": first_line + start, "line_end": first_line + index - 1}
        head = clean(paragraph[0])
        if CHAPTER_HEADING.match(head) and len(paragraph) <= 3:
            heading = clean(" ".join(paragraph))
            chapters.append(
                ParsedChapter(heading, [Block(heading, "heading", location)], dict(location))
            )
            continue
        verse = len(paragraph) > 1 and all(line.startswith(("  ", "\t")) for line in paragraph)
        text = (
            "\n".join(clean(line) for line in paragraph)
            if verse
            else clean(" ".join(line.strip() for line in paragraph))
        )
        if text:
            chapters[-1].blocks.append(Block(text, classify(text, verse=verse), location))
    return ParsedBook(
        title=title,
        author=_header_field(header, "Author"),
        language=_language(_header_field(header, "Language")),
        source_identifier=None,
        edition_label=_header_field(header, "Edition"),
        chapters=chapters,
    )


def _strip_gutenberg(raw: str) -> tuple[str, str, int]:
    """Return (header, body, line number of the body start)."""
    start = _GUTENBERG_START.search(raw)
    if start:
        end = _GUTENBERG_END.search(raw, start.end())
        body = raw[start.end() : end.start() if end else len(raw)]
        return raw[: start.start()], body, raw.count("\n", 0, start.end()) + 1
    # A small "Key: value" block at the top is metadata, not book text.
    match = re.match(r"(?:(?:Title|Author|Language|Edition): .+\n)+\n", raw)
    if match:
        return match.group(0), raw[match.end() :], raw.count("\n", 0, match.end()) + 1
    return "", raw, 1


def _header_field(header: str, name: str) -> str | None:
    match = re.search(rf"^{name}: *(.+)$", header, re.M)
    return clean(match.group(1)) or None if match else None


def _language(value: str | None) -> str:
    names = {spec.name.lower(): code for code, spec in LANGUAGES.items()}
    value = (value or "en").strip().lower()
    return names.get(value, value[:2])


def _stem(filename: str) -> str:
    stem = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", filename.replace("\\", "/").rsplit("/", 1)[-1])
    return clean(stem.replace("_", " "))[:200] or "Untitled"
