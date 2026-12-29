"""The look back at the memories of earlier sessions, with live Sarvam. It needs no database.

    python -m scripts.review_eval dev out.json
    python -m scripts.review_eval large out.json 3     # the same cases, many in one call
    python -m scripts.review_eval heldout out.json 3   # once, after the last change

The last number says how often each case runs. It needs SARVAM_API_KEY. Run one live script at a
time, because all of them share one limit. One case is one call, as in the app: each case runs the
prompt and the rules after it. Only the choice of the memories and the database are not there.

How a suggestion counts: it is useful when its memories are those of an expected one and the kind
fits. For three or more expected memories, two of them are enough. Every other one is wrong. An
expected one that no useful suggestion covers is missed.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import statistics
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from mitro.ai import sarvam as service
from mitro.ai.prompts import REVIEW_PROMPT
from mitro.ai.sarvam import CallLog, SarvamClient, SarvamError
from mitro.config import ROOT, Settings
from mitro.memory import review
from mitro.memory.gate import BadLayout

FOLDER = ROOT / "backend/evals/checks"
PACE = 4.0  # Seconds between two calls. Another process can share the limit of the provider.
MOST_INR = 1.0  # For one run of this script.
TYPES = {
    "question": "QUESTION_ASKED",
    "reflection": "REFLECTION_RECORDED",
    "note": "ANNOTATION_CREATED",
}


def load(name: str) -> list[dict[str, Any]]:
    file = f"review_{name}.json"
    data = (FOLDER / file).read_bytes().replace(b"\r\n", b"\n")
    frozen = (FOLDER / "FROZEN.sha256").read_text()
    if name != "dev" and f"{hashlib.sha256(data).hexdigest()} *{file}" not in frozen:
        raise SystemExit(f"{file} changed after it was frozen.")
    return json.loads(data)


def joined(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The cases of `dev` in two calls, as if each group was one book. A real call can have more
    memories than one small case, and a pair from two cases is wrong."""
    groups: list[dict[str, Any]] = []
    for name, languages in (("en", ("en",)), ("kn+hi", ("kn", "hi"))):
        memories: list[dict[str, Any]] = []
        right = []
        for case in (c for c in cases if c["language"] in languages):
            for one in case["right"]:
                refs = [f"M{int(ref[1:]) + len(memories)}" for ref in one["refs"]]
                right.append({**one, "refs": refs})
            memories += case["memories"]
        groups.append({"id": name, "class": "large", "memories": memories, "right": right})
    return groups


def batch_of(case: dict[str, Any]) -> review.Batch:
    first = datetime(2026, 11, 1, tzinfo=UTC)
    pages = {}
    for i, one in enumerate(case["memories"], start=1):
        day = first + timedelta(days=3 * one["session"])
        source = review.Source(uuid4(), TYPES[one["type"]], one["words"], day)
        pages[f"M{i}"] = review.Page(uuid4(), one["note"], one["changed"], [source])
    return review.Batch(None, None, "A novel", pages, [])


def score(case: dict[str, Any], kept: list[review.Suggestion]) -> dict[str, Any]:
    found: set[int] = set()
    useful = 0
    wrong = []
    for one in kept:
        for i, right in enumerate(case["right"]):
            same = set(one.refs) <= set(right["refs"]) and one.kind in right["kind"]
            if same and len(one.refs) >= 2:
                useful += i not in found
                found.add(i)
                break
        else:
            wrong.append([one.kind, *one.refs])
    missed = [right for i, right in enumerate(case["right"]) if i not in found]
    return {"useful": useful, "wrong": wrong, "missed": missed}


async def main(name: str, out: Path, repeat: int) -> None:
    service.MAX_ATTEMPTS = 1  # A second try of the client would come sooner than the pace.
    cases = (joined(load("dev")) if name == "large" else load(name)) * repeat
    # Without the file .env: only the key is needed here, and it stands in the environment.
    sarvam = SarvamClient(Settings(_env_file=None))
    rows: list[dict[str, Any]] = []
    spent = 0.0
    try:
        for case in cases:
            if spent >= MOST_INR:
                print(f"Stopped at {spent:.2f} rupees.")
                break
            batch, log = batch_of(case), CallLog()
            row: dict[str, Any] = {"id": case["id"], "class": case["class"]}
            try:
                proposals = await review.propose(sarvam, log, batch)
                row["tokens"] = [log.rows[-1].get(f"{way}_tokens") for way in ("input", "output")]
                kept, rejected = review.screen(proposals, batch)
                kept = await review.only_fair(sarvam, log, batch, kept, rejected)
                row |= score(case, kept)
                row["rejected"] = rejected
                row["said"] = [[p.kind, *p.refs, p.reason, *(q for _, q in p.quotes)]
                               for p in proposals]  # fmt: skip
            except (SarvamError, BadLayout) as error:
                row["error"] = str(error)
            row["seconds"] = sum(r["latency_ms"] for r in log.rows) / 1000
            row["inr"] = log.cost_inr
            spent += log.cost_inr
            rows.append(row)
            await asyncio.sleep(PACE)
    finally:
        await sarvam.close()
    good = [row for row in rows if "error" not in row]
    right = {case["id"]: len(case["right"]) for case in cases}
    quiet = [row for row in good if not right[row["id"]]]
    seconds = [row["seconds"] for row in rows]
    summary = {
        "set": f"{REVIEW_PROMPT} {name}",
        "calls": len(rows),
        "failed": len(rows) - len(good),
        "useful": f"{sum(r['useful'] for r in good)}/{sum(right[r['id']] for r in good)}",
        "missed": sum(len(r["missed"]) for r in good),
        "wrong": sum(len(r["wrong"]) for r in good),
        "quiet_cases_left_quiet": f"{sum(not r['wrong'] for r in quiet)}/{len(quiet)}",
        "refused_by_the_rules": sum(len(r["rejected"]) for r in good),
        "useful_per_call": round(sum(r["useful"] for r in good) / max(1, len(good)), 2),
        "seconds": f"median {statistics.median(seconds):.2f}, slowest {max(seconds):.2f}",
        "inr": round(spent, 4),
        "inr_per_call": round(spent / len(rows), 5),
        "clock": time.strftime("%Y-%m-%d %H:%M"),
    }
    dump = json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1)
    out.write_text(dump, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4) or sys.argv[1] not in ("dev", "large", "heldout"):
        raise SystemExit(__doc__)
    asyncio.run(main(sys.argv[1], Path(sys.argv[2]), int([*sys.argv, "1"][3])))
