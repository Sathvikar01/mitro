"""Give a parsed book its identity: hashes, stable passage keys and database ids."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from typing import Any

from mitro.ingestion.epub import parse_epub
from mitro.ingestion.model import Block, IngestionError, ParsedBook, ParsedChapter
from mitro.ingestion.pdf import parse_pdf
from mitro.ingestion.text import parse_txt, split_long

NAMESPACE = uuid.UUID("6f0e6c56-3f0b-5a51-9b0a-6f3f0a2c7d11")
MAX_PASSAGES = 30_000


@dataclass(slots=True)
class BuiltBook:
    book: dict[str, Any]
    chapters: list[dict[str, Any]]
    passages: list[dict[str, Any]]


def parse_file(data: bytes, filename: str) -> tuple[ParsedBook, str]:
    """Choose the parser from the bytes, not from the file name."""
    if not data:
        raise IngestionError("empty", "This file is empty.")
    if data.startswith(b"PK\x03\x04"):
        return parse_epub(data, filename), "epub"
    if data[:1024].lstrip().startswith(b"%PDF-"):
        return parse_pdf(data, filename), "pdf"
    if filename.lower().endswith((".epub", ".pdf")):
        raise IngestionError("wrong_type", "The file content does not match its name.")
    return parse_txt(data, filename), "txt"


def build_book(
    parsed: ParsedBook,
    file_format: str,
    data: bytes,
    *,
    owner_id: uuid.UUID | None,
    rights_note: str | None = None,
) -> BuiltBook:
    chapters = _merge_empty(parsed.chapters)
    if not any(block.kind != "heading" for chapter in chapters for block in chapter.blocks):
        raise IngestionError("no_text", "No readable text was found in this file.")
    split = [[part for block in c.blocks for part in split_long(block)] for c in chapters]
    if sum(map(len, split)) > MAX_PASSAGES:
        raise IngestionError("too_large", "This book has too many passages.")

    edition_hash = _sha("\x1d".join("\x1e".join(map(_known_as, blocks)) for blocks in split))
    book_id = uuid.uuid5(NAMESPACE, f"{owner_id or 'shared'}:{edition_hash}")
    chapter_rows: list[dict[str, Any]] = []
    passage_rows: list[dict[str, Any]] = []
    seq = 0
    for ordinal, (chapter, blocks) in enumerate(zip(chapters, split, strict=True), start=1):
        chapter_id = uuid.uuid5(book_id, f"c{ordinal}")
        first = seq + 1
        for position, block in enumerate(blocks, start=1):
            seq += 1
            key = f"c{ordinal:03d}/p{position:04d}/{_sha(_known_as(block))[:8]}"
            passage_rows.append(
                {
                    "id": uuid.uuid5(book_id, key),
                    "book_id": book_id,
                    "chapter_id": chapter_id,
                    "seq": seq,
                    "ordinal": position,
                    "stable_key": f"{edition_hash[:12]}/{key}",
                    "kind": block.kind,
                    "content": block.text,
                    "text_hash": _sha(block.text),
                    "source_location": json.dumps(block.location),
                }
            )
        chapter_rows.append(
            {
                "id": chapter_id,
                "book_id": book_id,
                "ordinal": ordinal,
                "title": chapter.title[:300],
                "first_seq": first,
                "last_seq": seq,
                "source_location": json.dumps(chapter.location),
            }
        )
    book = {
        "id": book_id,
        "owner_id": owner_id,
        "title": parsed.title[:500],
        "author": parsed.author[:300] if parsed.author else None,
        "language": parsed.language,
        "format": file_format,
        "file_hash": hashlib.sha256(data).hexdigest(),
        "edition_hash": edition_hash,
        "edition_label": parsed.edition_label,
        "source_identifier": parsed.source_identifier,
        "rights_note": rights_note,
        "chapter_count": len(chapter_rows),
        "passage_count": len(passage_rows),
        "word_count": sum(len(p["content"].split()) for p in passage_rows),
    }
    return BuiltBook(book, chapter_rows, passage_rows)


def _known_as(block: Block) -> str:
    """The text that names a passage. It is the same as before the importer kept these lines."""
    return block.text.replace("\n", " ") if block.from_layout else block.text


def _merge_empty(chapters: list[ParsedChapter]) -> list[ParsedChapter]:
    """Move a heading-only chapter (for example "Part One") into the chapter that follows."""
    result: list[ParsedChapter] = []
    carried: list[Block] = []
    for chapter in chapters:
        if any(block.kind != "heading" for block in chapter.blocks):
            result.append(ParsedChapter(chapter.title, carried + chapter.blocks, chapter.location))
            carried = []
        else:
            carried += chapter.blocks
    if carried and result:
        result[-1].blocks += carried
    return result


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()
