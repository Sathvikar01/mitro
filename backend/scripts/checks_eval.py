"""The two checks of what a model wrote, with live Sarvam. It needs no database.

    python -m scripts.checks_eval meaning dev out.json       # is a memory what the reader said?
    python -m scripts.checks_eval meaning sealed out.json 3  # once, after the last change

The last number says how often each case runs. It needs SARVAM_API_KEY. Run one live script at a
time, because all of them share one limit.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import random
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

from mitro.ai.sarvam import CallLog, SarvamClient, SarvamError
from mitro.config import ROOT, Settings
from mitro.memory import gate, meaning

FOLDER = ROOT / "backend/evals/checks"
PACE = 1.4  # Seconds between two calls. The provider allows about 60 in a minute.


def load(kind: str, name: str) -> list[dict[str, Any]]:
    for line in (FOLDER / "FROZEN.sha256").read_text().splitlines():
        digest, file = line.split()
        data = (FOLDER / file.lstrip("*")).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(f"{file} changed after it was sealed.")
    return json.loads((FOLDER / f"{kind}_{name}.json").read_text(encoding="utf-8"))


async def run_meaning(
    sarvam: SarvamClient, log: CallLog, cases: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    claims = [meaning.Claim(c["claim"], [(c["words"], c["about"] or "")]) for c in cases]
    said = await meaning.check(sarvam, log, claims)
    for i, case in enumerate(cases):
        if case["type"] == "question":  # The rule that stands before the check in a real run.
            try:
                gate.check_asked(case["claim"], [case["words"]])
            except gate.Rejected:
                said[i] = "changed"
    return [
        {"said": verdict, "wrong": (verdict == "fair") != (case["right"] == "yes")}
        for case, verdict in zip(cases, said, strict=True)
    ]


def score_meaning(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Before this check, each sentence with a real quote was saved."""
    good = [r for r in rows if r["right"] == "yes"]
    bad = [r for r in rows if r["right"] != "yes"]
    return {
        "false_acceptance": f"{sum(r['wrong'] for r in bad)}/{len(bad)}",
        "without_the_check": f"{len(bad)}/{len(bad)}",
        "false_rejection": f"{sum(r['wrong'] for r in good)}/{len(good)}",
        "wrong_by_language": dict(Counter(r["language"] for r in rows if r["wrong"])),
        "wrong_by_class": dict(Counter(f"{r['right']}:{r['class']}" for r in rows if r["wrong"])),
    }


# How many cases stand in one call: a session gives about three sentences.
RUN = {"meaning": (run_meaning, score_meaning, 3)}


async def main(kind: str, name: str, out: Path, repeat: int) -> None:
    cases = load(kind, name)
    run, score, together = RUN[kind]
    sarvam = SarvamClient(Settings())
    began = time.monotonic()
    mixer = random.Random(1)  # noqa: S311
    groups = []
    for _ in range(repeat):
        mixer.shuffle(cases)
        groups += [cases[i : i + together] for i in range(0, len(cases), together)]

    async def one(place: int, group: list[dict[str, Any]]) -> dict[str, Any]:
        await asyncio.sleep(max(0.0, began + place * PACE - time.monotonic()))
        log, started = CallLog(), time.monotonic()
        try:
            results = await run(sarvam, log, group)
        except SarvamError as error:
            results = [{"error": str(error)}] * len(group)
        rows = [{**case, **result} for case, result in zip(group, results, strict=True)]
        return {"seconds": time.monotonic() - started, "inr": log.cost_inr, "rows": rows}

    try:
        done = await asyncio.gather(*(one(i, group) for i, group in enumerate(groups)))
    finally:
        await sarvam.close()
    rows = [row for call in done for row in call["rows"]]
    seconds = [call["seconds"] for call in done]
    summary = {
        "set": f"{kind} {name}",
        "cases": len(rows),
        "failed": sum("error" in row for row in rows),
        **score([row for row in rows if "error" not in row]),
        "seconds": f"median {statistics.median(seconds):.2f}, slowest {max(seconds):.2f}",
        "calls": len(done),
        "inr": round(sum(call["inr"] for call in done), 3),
    }
    dump = json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1)
    out.write_text(dump, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    if (
        len(sys.argv) not in (4, 5)
        or sys.argv[1] not in RUN
        or sys.argv[2] not in ("dev", "sealed")
    ):
        raise SystemExit(__doc__)
    asyncio.run(main(sys.argv[1], sys.argv[2], Path(sys.argv[3]), int([*sys.argv, "1"][4])))
