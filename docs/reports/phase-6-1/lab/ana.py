import json,sys
R="C:/Users/arsat/.serene-lab/runs/"; B="C:/Users/arsat/.t3/projects/serene-reads/backend/evals/memory/"
L=lambda p: json.load(open(p,encoding="utf-8"))
name=sys.argv[1]
run=L(R+f"base-{name}.json")["results"]
notes={n["id"]:n for n in L(B+"annotations.json")} if name=="frozen" else {r["id"]:r["annotation"] for r in L(B+"independent.json")}
sc={s["id"]:s for s in L(B+("scenarios.json" if name=="frozen" else "independent.json"))}
for r in run:
    n=notes[r["id"]]["follow_up"]; q=sc[r["id"]]["follow_up"]; act=[m for m in r["memories"] if m["status"]=="active"]
    right={m["text"] for m in act if set(n["evidence"])&set(m["evidence"])}
    miss=r["check"]["missing"]; ex=r["check"]["extra"]; A=r["with_memory"]; bad=[]
    if n["use"]=="must" and any(not right&set(a["used"]) for a in A): bad.append("MISS stored=%d shown=%d used=%d/3"%(bool(right),sum(bool(right&set(a["shown"])) for a in A),sum(bool(right&set(a["used"])) for a in A)))
    if n["use"]=="must_not" and any(a["shown"] for a in A): bad.append("UNWANTED shown=%d mentioned=%d"%(sum(bool(a["shown"]) for a in A),sum(bool(a["notes"]) for a in A)))
    if bad or miss or ex:
        print("#",r["id"],r["category"],q["language"],n["use"],bad,r["rejected"])
        if bad: print("  Q:",q["question"][:140],"|",(q.get("selection") or "")[:50]); print("  shown:",[x[:90] for x in A[0]["shown"]]," right:",[t[:100] for t in right])
        if miss: print("  MISSING:",[m[:90] for m in miss])
        if ex: print("  EXTRA:",[m[:90] for m in ex])
