import json,math
from collections import Counter
L="LAB/"; key=json.load(open(L+"judge-key.json"))
q={r["id"]+a["id"]:a for r in json.load(open(L+"runs/sealed-G.json",encoding="utf-8"))["results"] for a in r["asks"]}
print([k for k in next(iter(q.values()))])
tot={}; per=[]; pairs=Counter()
for b in("alice","home"):
    packs={p["id"]:p for p in json.load(open(L+f"judge/answers-{b}.json",encoding="utf-8"))}
    v=json.load(open(L+f"judge/verdict-{b}.json",encoding="utf-8")); assert {x["id"] for x in v}==set(packs) and len(v)==len(packs)
    for x in v:
        s={side:x[f"answer_{i}"] for i,side in enumerate(key[x["id"]],1)}
        st={side:packs[x["id"]][f"answer_{i}"]["status"] for i,side in enumerate(key[x["id"]],1)}
        own="from_memory" in st.values()
        for side,y in s.items():
            tot.setdefault((b,side),Counter())[y["verdict"]]+=1; tot.setdefault(("all",side),Counter())[y["verdict"]]+=1
            if y["personal"]: per.append((x["id"],side,y.get("why","")[:140]))
        f=lambda y:y["verdict"] in("false","spoiler")
        pairs["both" if f(s["with"]) and f(s["without"]) else "with only" if f(s["with"]) else "without only" if f(s["without"]) else "none"]+=1
        if own: pairs["from_memory questions"]+=1
for k,c in tot.items(): print(k,dict(c))
print(pairs); n=pairs["with only"]+pairs["without only"]; k=min(pairs["with only"],pairs["without only"])
print("mcnemar p",round(min(1,2*sum(math.comb(n,i) for i in range(k+1))/2**n),3)); print(*per,sep="\n")
