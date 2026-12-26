"""Merge two independent annotations. A verdict counts only when both agree, the rest is "may".

python merge.py CASES1 [CASES2] -- NOTES1 NOTES2 OUT_CASES OUT_NOTES
Prints only the agreement, never a case.
"""

import json
import sys
from collections import Counter
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def near(f, g):
    return set(f["evidence"]) & set(g["evidence"]) and set(f["kinds"]) & set(g["kinds"])


i = sys.argv.index("--")
cases = [s for p in sys.argv[1:i] for s in load(p)]
n1, n2, oc, on = sys.argv[i + 1 :]
one, two = ({a["id"]: a for a in load(p)} for p in (n1, n2))
out = []
same = total = facts = both = 0
for s in cases:
    a, b = one[s["id"]], two[s["id"]]
    exp, acc = [], a["acceptable"] + b["acceptable"]
    for f in a["expected"]:
        g = next((g for g in b["expected"] if near(f, g)), None)
        if g:
            exp.append(
                {
                    "fact": f["fact"],
                    "kinds": sorted(set(f["kinds"]) | set(g["kinds"])),
                    "evidence": sorted(set(f["evidence"]) | set(g["evidence"])),
                }
            )
        else:
            acc.append(f)
    acc += [g for g in b["expected"] if not any(near(f, g) for f in a["expected"])]
    facts += len(a["expected"]) + len(b["expected"])
    both += 2 * len(exp)
    asks = []
    for p, q in zip(a["asks"], b["asks"], strict=True):
        assert p["id"] == q["id"]
        total += 1
        same += p["use"] == q["use"]
        rel = set(p["relevant"]) & set(q["relevant"])
        any_ = set(p["relevant"] + p["tolerated"] + q["relevant"] + q["tolerated"])
        use = (
            "must"
            if p["use"] == q["use"] == "must" and rel
            else "must_not"
            if p["use"] == q["use"] == "must_not"
            else "may"
        )
        asks.append(
            {
                "id": p["id"],
                "use": use,
                "relevant": sorted(rel),
                "tolerated": sorted(any_ - rel),
                "why": p["why"] + " / " + q["why"],
            }
        )
    out.append(
        {
            "id": s["id"],
            "expected": exp,
            "acceptable": acc,
            "forbidden": a["forbidden"] + b["forbidden"],
            "asks": asks,
        }
    )


def save(path, data):
    text = json.dumps(data, ensure_ascii=False, indent=1)
    Path(path).write_text(text, encoding="utf-8", newline="\n")


save(oc, cases)
save(on, out)
print(
    "same verdict",
    same,
    "of",
    total,
    "| facts in both",
    both,
    "of",
    facts,
    "|",
    Counter(q["use"] for a in out for q in a["asks"]),
    "| expected",
    sum(len(a["expected"]) for a in out),
)
