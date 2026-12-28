"""The checks of what a model wrote, with live Sarvam. It needs no database.

    python -m scripts.checks_eval meaning dev out.json       # is a memory what the reader said?
    python -m scripts.checks_eval meaning sealed out.json 3  # once, after the last change
    python -m scripts.checks_eval repeat dev out.json        # does a thought find its memory?
    python -m scripts.checks_eval repeat heldout out.json 3
    python -m scripts.checks_eval back dev out.json 3        # does the reader take it back?
    python -m scripts.checks_eval claims dev out.json        # do the passages show each sentence?
    python -m scripts.checks_eval claims heldout out.json 3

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
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from mitro.ai import claims
from mitro.ai.sarvam import CallLog, SarvamClient, SarvamError
from mitro.config import ROOT, Settings
from mitro.memory import dream, gate, meaning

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


# The memories that stand next to the one of the case.
OTHERS = ("Asked what the word 'heirloom' means here.", "Finds the descriptions of food lively.")
TYPES = {
    "question": "QUESTION_ASKED",
    "reflection": "REFLECTION_RECORDED",
    "note": "ANNOTATION_CREATED",
}


async def run_repeat(
    sarvam: SarvamClient, log: CallLog, cases: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """The prompt of the consolidation, the gate and the check. Only the database is not there."""
    [case] = cases
    now = datetime.now(UTC)
    said = gate.Evidence(uuid4(), TYPES[case["type"]], case["words"], "", now)
    memories = {
        f"M{i}": gate.Memory(uuid4(), "semantic", text, "active", [uuid4()], now)
        for i, text in enumerate((OTHERS[0], case["memory"], OTHERS[1]), start=1)
    }
    batch = dream.Batch(uuid4(), None, "A novel", {"E1": said}, [], memories)
    drafts, rejected = dream._screen(await dream._propose(sarvam, log, batch), batch)
    drafts = await dream._only_fair(sarvam, log, batch, drafts, rejected)
    found = [d.action if d.target in (None, memories["M2"]) else "wrong_memory" for _, d in drafts]
    support = "same" in found
    return [
        {
            "said": found or [reason for _, reason in rejected] or ["nothing"],
            "wrong": support != (case["right"] == "same") or "wrong_memory" in found,
        }
    ]


async def run_back(
    sarvam: SarvamClient, log: CallLog, cases: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Whether the later words of the reader take a memory away."""
    said = await meaning.taken_back(sarvam, log, [(c["memory"], c["words"]) for c in cases])
    return [
        {"said": back, "wrong": back != (c["right"] == "back")}
        for c, back in zip(cases, said, strict=True)
    ]


def score_back(rows: list[dict[str, Any]]) -> dict[str, Any]:
    stays = [r for r in rows if r["right"] != "back"]
    goes = [r for r in rows if r["right"] == "back"]
    return {
        "wrongly_taken_away": f"{sum(r['wrong'] for r in stays)}/{len(stays)}",
        "wrongly_kept": f"{sum(r['wrong'] for r in goes)}/{len(goes)}",
        "wrong": [f"{r['id']}:{r['right']}" for r in rows if r["wrong"]],
    }


def score_repeat(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """`dream_v2` wrote nothing for a repeated thought, so it had no second source."""
    again = [r for r in rows if r["right"] == "same"]
    other = [r for r in rows if r["right"] != "same"]
    return {
        "repeated_thoughts_linked": f"{sum(not r['wrong'] for r in again)}/{len(again)}",
        "wrongly_linked": f"{sum(r['wrong'] for r in other)}/{len(other)}",
        "other_thoughts_kept": f"{sum(bool({'add', 'update'} & {*r['said']}) for r in other)}"
        f"/{len(other)}",
        "wrong": dict(Counter(f"{r['right']}:{r['class']}" for r in rows if r["wrong"])),
    }


async def run_claims(
    sarvam: SarvamClient, log: CallLog, cases: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    [case] = cases
    parts = [part["text"] for part in case["answer"]]
    found = await claims.unproven(sarvam, log, case["question"], parts, case["passages"])
    wrong = {i for i, part in enumerate(case["answer"]) if part["right"] == "bad"}
    return [{"said": sorted(found), "missed": sorted(wrong - found), "extra": sorted(found - wrong),
             "wrong": found != wrong}]  # fmt: skip


def score_claims(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Before this check, a sentence without a new name went to the reader."""
    bad = sum(part["right"] == "bad" for r in rows for part in r["answer"])
    good = sum(len(r["answer"]) for r in rows) - bad
    missed = [r for r in rows if r["missed"]]
    extra = [r for r in rows if r["extra"]]
    return {
        "unproven_let_in": f"{sum(len(r['missed']) for r in rows)}/{bad}",
        "proven_refused": f"{sum(len(r['extra']) for r in rows)}/{good}",
        "missed_by": dict(Counter(f"{r['language']}:{r['class']}" for r in missed)),
        "refused_by": dict(Counter(f"{r['language']}:{r['class']}" for r in extra)),
    }


# How many cases stand in one call, for a session gives about three sentences, and how many calls
# one group makes.
RUN = {
    "meaning": (run_meaning, score_meaning, 3, 1),
    "repeat": (run_repeat, score_repeat, 1, 2),
    "back": (run_back, score_back, 2, 1),
    "claims": (run_claims, score_claims, 1, 1),
}


async def main(kind: str, name: str, out: Path, repeat: int) -> None:
    cases = load(kind, name)
    run, score, together, calls = RUN[kind]
    sarvam = SarvamClient(Settings())
    began = time.monotonic()
    mixer = random.Random(1)  # noqa: S311
    groups = []
    for _ in range(repeat):
        mixer.shuffle(cases)
        groups += [cases[i : i + together] for i in range(0, len(cases), together)]

    async def one(place: int, group: list[dict[str, Any]]) -> dict[str, Any]:
        await asyncio.sleep(max(0.0, began + place * calls * PACE - time.monotonic()))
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
        or sys.argv[2] not in ("dev", "sealed", "heldout")
    ):
        raise SystemExit(__doc__)
    asyncio.run(main(sys.argv[1], sys.argv[2], Path(sys.argv[3]), int([*sys.argv, "1"][4])))
