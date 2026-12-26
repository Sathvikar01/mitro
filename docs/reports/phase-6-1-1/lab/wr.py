import json,sys
N=json.load(open("dev2/dev2.notes.json",encoding="utf-8")); 
S=sys.argv[1:]
R={n:{r["id"]:r for r in json.load(open(f"runs/{n}.json",encoding="utf-8"))["results"]} for n in S}
f=lambda x:x[0] if isinstance(x,list) else x
def lab(rid,aid):
    n=N[rid] if isinstance(N,dict) else next(x for x in N if x["id"]==rid)
    a=n["asks"]; return a[aid] if isinstance(a,dict) else next(x for x in a if x["id"]==aid)
for rid,r in R[S[-1]].items():
    for i,a in enumerate(r["asks"]):
        l=lab(rid,a["id"])
        if l.get("use")!="must_not": continue
        xs=[f(R[n][rid]["asks"][i]["with_memory"]) for n in S]
        if any(x["noted"] or x.get("notes") for x in xs):
            h=next(x for x in xs[::-1] if x.get("notes"))
            print(rid,a["id"],a["style"],[len(x.get("notes")or[]) for x in xs],[x["status"][:8] for x in xs],a["question"][:120],"=>",str(h["notes"])[:200])
