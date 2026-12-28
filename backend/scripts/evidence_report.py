"""Compare two runs of `tests/test_evidence.py`, for example before and after a new ranking.

    EVIDENCE_REPORT=before.jsonl uv run pytest tests/test_evidence.py
    (change the search)
    EVIDENCE_REPORT=after.jsonl uv run pytest tests/test_evidence.py
    uv run python -m scripts.evidence_report before.jsonl after.jsonl

No paid call. The times come from this computer, so compare only runs from the same one. A run adds
its lines to the file, so use a new name each time.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path
from typing import Any

NUMBERS = ("candidates", "prompt_characters", "retrieval_ms")


def read(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def table(runs: list[list[dict[str, Any]]]) -> str:
    """The median of each number for each path, then what went wrong in each case."""
    lines = [
        f"{'path':<12}{'number':<20}" + "".join(f"{f'run {i + 1}':>10}" for i in range(len(runs)))
    ]
    for path in dict.fromkeys(row["path"] for run in runs for row in run):
        for number in NUMBERS:
            values = [[row[number] for row in run if row["path"] == path] for run in runs]
            cells = "".join(f"{statistics.median(v) if v else 0:>10.1f}" for v in values)
            lines.append(f"{path:<12}{number:<20}{cells}")
    for kind, meaning in (("unsafe", "SAFETY"), ("lost", "required"), ("missed", "optional")):
        for i, run in enumerate(runs, start=1):
            found = [f"{row['case']}, {row['path']}: {what}" for row in run for what in row[kind]]
            lines.append(f"run {i}, {meaning}: {len(found)}")
            lines += [f"  {line}" for line in sorted(found) if kind != "missed"]
    return "\n".join(lines)


def main() -> None:
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    runs = [read(Path(name)) for name in sys.argv[1:]]
    print(table(runs))
    if any(row["unsafe"] or row["lost"] for row in runs[-1]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
