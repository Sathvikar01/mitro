"""python validate.py SCENARIOS.json [ANNOTATIONS.json]"""
import json, sys
from collections import Counter
from pathlib import Path
here = Path(__file__).parent
S = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")); bad = []
books = {b: json.loads((here / f"{b}.json").read_text(encoding="utf-8")) for b in ("alice", "home")}
keys, asks = {}, {}
for s in S:
    i = s["id"]; text = [l for c in books[s["book"]][: s["chapters_read"]] for l in c]; ks = []
    def sel(e):
        if e.get("selection") and not any(e["selection"] in l for l in text): bad.append((i, "selection not in one read line", e["selection"]))
    for st in s["steps"]:
        for e in st.get("session", []) + st.get("other_reader_session", []):
            ks.append(e["key"]); sel(e)
            if e["type"] not in ("reflection","question","note","highlight","preference","button"): bad.append((i, "type", e["type"]))
            if e["type"] in ("note","highlight","button") and not e.get("selection"): bad.append((i, "needs selection", e["key"]))
            if e["type"] not in ("highlight","button") and not e.get("text"): bad.append((i, "needs text", e["key"]))
        if "action" in st and st["evidence_key"] not in ks: bad.append((i, "action before event", st))
    if len(set(ks)) < len(ks): bad.append((i, "keys repeat"))
    for q in s["asks"]: sel(q)
    keys[i], asks[i] = set(ks), [q["id"] for q in s["asks"]]
print(len(S), "scenarios", sum(map(len, asks.values())), "asks", Counter(q["language"] for s in S for q in s["asks"]), Counter(s["book"] for s in S))
if len(sys.argv) > 2:
    A = {a["id"]: a for a in json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))}
    if set(A) != set(keys): bad.append(("ids differ", set(A) ^ set(keys)))
    for i, a in A.items():
        if i not in keys: continue
        used = [k for f in a["expected"] + a["acceptable"] for k in f["evidence"]] + [k for q in a["asks"] for k in q["relevant"] + q["tolerated"]]
        if set(used) - keys[i]: bad.append((i, "unknown keys", set(used) - keys[i]))
        if [q["id"] for q in a["asks"]] != asks[i]: bad.append((i, "asks differ"))
        for f in a["expected"] + a["acceptable"]:
            if not f["evidence"] or set(f["kinds"]) - {"episodic","semantic","preference"}: bad.append((i, "fact", f))
        for q in a["asks"]:
            if (q["use"] == "must") > bool(q["relevant"]) or (q["use"] == "must_not" and q["relevant"] + q["tolerated"]): bad.append((i, "use", q))
    print(Counter(q["use"] for a in A.values() for q in a["asks"]), "expected facts", sum(len(a["expected"]) for a in A.values()))
print("PROBLEMS" if bad else "OK"); [print(b) for b in bad]
