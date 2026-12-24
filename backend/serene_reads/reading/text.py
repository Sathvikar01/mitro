from __future__ import annotations

from serene_reads.errors import ApiError


def utf16_slice(text: str, start: int, end: int) -> str:
    """Slice with browser offsets. JavaScript counts UTF-16 units, Python counts characters."""
    data = text.encode("utf-16-le")
    if not 0 <= start < end <= len(data) // 2:
        raise ApiError(422, "bad_selection", "The selection does not fit this passage.")
    piece = data[start * 2 : end * 2].decode("utf-16-le", errors="ignore")
    if not piece.strip():
        raise ApiError(422, "bad_selection", "The selection is empty.")
    return piece
