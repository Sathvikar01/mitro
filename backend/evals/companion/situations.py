"""Pairs that the situation search proposes, without any paid call.

    python evals/companion/situations.py OUT.json LAST_A LAST_B BOOK_A BOOK_B

A book is a Gutenberg text file, or NAME@passages.json: the cached passages of the app, each one
[title, seq, kind, chapter, text, vector or null]. LAST is the last read passage, 0 for all.
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path
from typing import Any

from mitro.companion.connections import best, same_situation


def passages(source: str, last: int, latest: bool) -> list[dict[str, Any]]:
    if "@" in source:
        name, file = source.split("@", 1)
        rows = [r for r in json.loads(Path(file).read_text("utf-8")) if r[0].startswith(name)]
        found = [(r[0], r[1], r[4], r[5]) for r in rows if r[2] == "text"]
    else:
        text = Path(source).read_text("utf-8-sig")
        title = re.search(r"^Title: (.+)$", text, re.MULTILINE)
        assert title is not None
        body = re.split(r"\*\*\* (?:START|END) OF[^\n]*\n", text)[1]
        parts = [re.sub(r"\s*\n\s*", " ", p).strip() for p in re.split(r"\n\s*\n", body)]
        found = [(title[1], n, p, None) for n, p in enumerate(parts) if len(p) > 20]
    return [
        {"id": f"{title}:{seq}", "book_id": title, "seq": seq, "content": text, "title": title,
         "latest": latest, "fresh": True, "vector": vector}
        for title, seq, text, vector in found if not last or seq <= last
    ]  # fmt: skip


def cosine(a: list[float] | None, b: list[float] | None) -> float:
    if not a or not b:
        return 0
    return sum(x * y for x, y in zip(a, b, strict=True)) / math.hypot(*a) / math.hypot(*b)


def main(out: str, last_a: str, last_b: str, book_a: str, book_b: str) -> None:
    rows = passages(book_a, int(last_a), True) + passages(book_b, int(last_b), False)
    pairs = same_situation(rows)
    near = {(p.a["id"], p.b["id"]): cosine(p.a["vector"], p.b["vector"]) for p in pairs}
    chosen = [
        {"theme": p.theme, **{
            side: {"book": row["title"], "seq": row["seq"], "text": row["content"], "quote": quote}
            for side, row, quote in (("a", p.a, p.quote_a), ("b", p.b, p.quote_b))
        }}
        for p in best(pairs, near)
    ]  # fmt: skip
    Path(out).write_text(json.dumps(chosen, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(len(rows), "passages,", len(pairs), "pairs,", len(chosen), "asked")


if __name__ == "__main__":
    main(*sys.argv[1:])
