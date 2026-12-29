"""Score paired look-back outputs. Never import this into the retrieval system."""

import json
import math
import random
import sys
from pathlib import Path
from statistics import mean, median


def hits(pair: dict, side: str) -> int:
    return len(set(pair["gold"]) & set(pair[side]["ids"]))


def full(pair: dict, side: str) -> bool:
    return hits(pair, side) == len(pair["gold"])


def interval(groups: list[list[dict]]) -> list[float]:
    rng = random.Random(71)  # noqa: S311 -- sampling, not security
    values = []
    counts = [(sum(full(p, "new") - full(p, "old") for p in group), len(group)) for group in groups]
    for _ in range(10_000):
        changes, sizes = zip(*rng.choices(counts, k=len(groups)), strict=True)
        values.append(sum(changes) / sum(sizes))
    values.sort()
    return [round(100 * values[i], 2) for i in (250, 9749)]


def score(root: Path, names: list[str], complete: int) -> dict:
    records = [
        json.loads((root.parent / f"{root.name}-{name}-{complete}.json").read_text(encoding="utf8"))
        for name in names
    ]
    groups = [[p for p in r["pairs"] if p["gold"]] for r in records]
    pairs = [p for g in groups for p in g]
    multi = [p for p in pairs if len(p["gold"]) > 1]
    report = {
        "eligible": len(pairs),
        "excluded": sum(r["total"] - len(r["pairs"]) for r in records),
        "empty_gold": sum(len(r["pairs"]) for r in records) - len(pairs),
        "multi": len(multi),
        "wins": sum(full(p, "new") and not full(p, "old") for p in pairs),
        "losses": sum(full(p, "old") and not full(p, "new") for p in pairs),
        "interval_pp": interval(groups) if len(groups) > 1 else None,
        "by_group_n_old_new": {
            name: [len(g), *[sum(full(p, side) for p in g) for side in ("old", "new")]]
            for name, g in zip(names, groups, strict=True)
        },
    }
    for side in ("old", "new"):
        calls = [p[side] for r in records for p in r["pairs"]]
        times = sorted(c["ms"] for c in calls)
        report[side] = {
            "all": sum(full(p, side) for p in pairs),
            "any": sum(hits(p, side) > 0 for p in pairs),
            "mean_recall": round(mean(hits(p, side) / len(p["gold"]) for p in pairs), 4),
            "all_multi": sum(full(p, side) for p in multi),
            "read_inputs": sum(c["inputs"] for c in calls),
            "index_inputs": sum(r["index_inputs"] for r in records) if side == "new" else 0,
            "p50_ms": round(median(times), 2),
            "p95_ms": times[math.ceil(0.95 * len(times)) - 1],
        }
    for kind in sorted({p["type"] for p in pairs if "type" in p}):
        group = [p for p in pairs if p["type"] == kind]
        report.setdefault("by_type_n_old_new", {})[kind] = [
            len(group),
            *[sum(full(p, side) for p in group) for side in ("old", "new")],
        ]
    return report


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    reports = {
        name: score(folder / f"mitro-{run}", names, complete)
        for run, names in [("final", list("23456789")), ("books", ["alice"]), ("books", ["jungle"])]
        for complete, name in enumerate(
            [("locomo" if run == "final" else names[0]) + suffix for suffix in ("_raw", "_covered")]
        )
    }
    for run in ("transfer", "offline"):
        reports[run] = score(folder / f"mitro-{run}", [f"lm{i}" for i in range(25)], 0)
    reports["bare"] = score(folder / "mitro-bare", list("23456789"), 0)
    print(json.dumps(reports, indent=2))
