"""Text PDF parser. A scanned PDF has no text layer and is refused with a clear message."""

from __future__ import annotations

import io
import re
from collections import Counter

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from mitro.ingestion.model import Block, IngestionError, ParsedBook, ParsedChapter
from mitro.ingestion.text import CHAPTER_HEADING, classify, clean

MAX_PAGES = 1500
PAGES_PER_FALLBACK_CHAPTER = 15

_PAGE_NUMBER = re.compile(r"^(?:page\s+)?(?:\d{1,4}|[ivxlc]{1,7})$", re.I)
_NUMBERED_CHAPTER = re.compile(r"^(Chapter|Book|Part|Letter|Stave)\s+(\d+)\b", re.I)
_ENDS_SENTENCE = re.compile(r"[.!?:;।][\"'”’)\]]*$")


def parse_pdf(data: bytes, filename: str) -> ParsedBook:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise IngestionError("pdf_locked", "This PDF needs a password.")
        if len(reader.pages) > MAX_PAGES:
            raise IngestionError("too_large", f"This PDF has more than {MAX_PAGES} pages.")
        pages = [(page.extract_text() or "").split("\n") for page in reader.pages]
        outline = _outline(reader)
        info = reader.metadata
        title = clean(str(info.title)) if info and info.title else ""
        author = clean(str(info.author)) if info and info.author else ""
    except IngestionError:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, RecursionError, OSError) as error:
        raise IngestionError("bad_pdf", "This PDF is damaged and cannot be read.") from error

    pages = [[clean(line) for line in lines] for lines in pages]
    if sum(len(line) for lines in pages for line in lines) < 40 * max(1, len(pages)):
        raise IngestionError(
            "no_text_layer", "This PDF is a scan without text. Use an EPUB or a text PDF."
        )
    return ParsedBook(
        title=title or clean(filename.rsplit(".", 1)[0].replace("_", " ")) or "Untitled",
        author=author or None,
        language="en",
        source_identifier=None,
        edition_label=None,
        chapters=_chapters(_drop_running_lines(pages), outline),
    )


def _outline(reader: PdfReader) -> dict[int, str]:
    marks: dict[int, str] = {}
    for item in reader.outline:
        if isinstance(item, list):
            continue  # Nested entries are sections inside a chapter.
        page = reader.get_destination_page_number(item)
        if page is not None and page >= 0 and item.title:
            marks.setdefault(page, clean(str(item.title))[:300])
    return marks


def _drop_running_lines(pages: list[list[str]]) -> list[list[str]]:
    """Remove page numbers and the header or footer line that most pages repeat.

    "Chapter 3" is such a line, but the first page that shows a new number keeps it as a heading.
    """
    edges = Counter(
        re.sub(r"\d+", "#", line)
        for lines in pages
        for line in {next(filter(None, lines), ""), next(filter(None, reversed(lines)), "")}
        if line
    )
    limit = max(3, len(pages) // 3)
    repeated = {line for line, count in edges.items() if count >= limit}
    openings = _numbered_openings(pages)
    result = []
    for index, lines in enumerate(pages):
        kept = list(lines)
        for position in (0, -1):
            while kept and (
                not kept[position]
                or _PAGE_NUMBER.match(kept[position])
                or re.sub(r"\d+", "#", kept[position]) in repeated
            ):
                if index in openings and kept[position] and (position == 0 or len(kept) == 1):
                    break
                kept.pop(position)
        result.append(kept)
    return result


def _numbered_openings(pages: list[list[str]]) -> set[int]:
    """The pages with a first line like "Chapter 3" that has another number than the one before."""
    found: dict[str, list[tuple[int, str]]] = {}
    for index, lines in enumerate(pages):
        top = next(filter(None, lines), "")
        match = _NUMBERED_CHAPTER.match(top) if CHAPTER_HEADING.match(top) else None
        if match:
            seen = found.setdefault(match[1].lower(), [])
            if not seen or seen[-1][1] != match[2]:
                seen.append((index, match[2]))
    # With only one number, for example "Book 1 of the Lamp", it is the name of the book.
    return {index for seen in found.values() if len(seen) > 1 for index, _ in seen}


def _chapters(pages: list[list[str]], outline: dict[int, str]) -> list[ParsedChapter]:
    chapters: list[ParsedChapter] = [ParsedChapter("Beginning", location={"page": 1})]
    has_headings = any(CHAPTER_HEADING.match(line) for lines in pages for line in lines)
    typical = _typical_width(pages)
    pending: list[str] = []
    pending_page = 1
    count = 0

    def flush() -> None:
        nonlocal count
        text = clean(" ".join(pending))
        pending.clear()
        if text:
            count += 1
            chapters[-1].blocks.append(
                Block(text, classify(text), {"page": pending_page, "block": count})
            )

    for number, lines in enumerate(pages, start=1):
        if number - 1 in outline:
            flush()
            chapters.append(ParsedChapter(outline[number - 1], location={"page": number}))
        elif not outline and not has_headings and number % PAGES_PER_FALLBACK_CHAPTER == 1:
            flush()
            last = min(len(pages), number + PAGES_PER_FALLBACK_CHAPTER - 1)
            chapters.append(ParsedChapter(f"Pages {number} to {last}", location={"page": number}))
        for line in lines:
            if not line:
                flush()
                continue
            if not outline and CHAPTER_HEADING.match(line):
                flush()
                chapters.append(ParsedChapter(line, location={"page": number}))
                chapters[-1].blocks.append(Block(line, "heading", {"page": number}))
                continue
            if not pending:
                pending_page = number
            pending.append(line)
            # A short line that ends a sentence is the last line of a paragraph.
            if len(line) < typical * 0.8 and _ENDS_SENTENCE.search(line):
                flush()
    flush()
    return chapters


def _typical_width(pages: list[list[str]]) -> int:
    widths = sorted(len(line) for lines in pages for line in lines if len(line) > 20)
    return widths[len(widths) * 3 // 4] if widths else 60
