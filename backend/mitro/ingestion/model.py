from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Kind = Literal["text", "heading", "verse", "break"]


class IngestionError(ValueError):
    """The file cannot become a book. `code` is stable; the message is for the reader."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(slots=True)
class Block:
    text: str
    kind: Kind
    location: dict[str, Any]
    # The layout of the file shows the lines of this verse. An older import has spaces there, so the
    # identity of the book and of the passage must not depend on them.
    from_layout: bool = False


@dataclass(slots=True)
class ParsedChapter:
    title: str
    blocks: list[Block] = field(default_factory=list)
    location: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ParsedBook:
    title: str
    author: str | None
    language: str
    source_identifier: str | None
    edition_label: str | None
    chapters: list[ParsedChapter]
