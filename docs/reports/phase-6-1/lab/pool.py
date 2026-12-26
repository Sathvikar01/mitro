import sys; sys.path.insert(0,"C:/Users/arsat/.serene-lab")
from rlab import *
run=json.load(open(LAB/"runs/dev-A1.json",encoding="utf-8")); notes={n["id"]:n for n in json.load(open(LAB/"dev/dev.notes.json",encoding="utf-8"))}
R=list(rows(run,notes)); Q=lambda t:f"task: search result | query: {t}"; D=lambda t:f"title: none | text: {t}"
print({k:type(v).__name__ for k,v in run["results"][0].items()})
book={r["id"]:r.get("book","alice") for r in run["results"]}
allm={}
for r in run["results"]:
    for m in r["memories"]:
        if m["status"]=="active" and D(m["text"]) in cache: allm.setdefault(book[r["id"]],[]).append((r["id"],m))
print({k:len(v) for k,v in allm.items()})
for name,own in (("model",0),("max own",1)):
    ranks=[]
    for r,a,l,c in R:
        if l["use"]!="must": continue
        right=[m for m,g in c if g==2]
        if not right: continue
        q=vec(Q(a["question"])); f=lambda rr,m:max(q@vec(D(m["text"])), q@vec(D(words(rr,m))) if own else -1)
        best=max(f(r,m) for m in right); byid={x["id"]:x for x in run["results"]}
        ranks.append(1+sum(f(byid[i],m)>best for i,m in allm[book[r["id"]]] if i!=r["id"])+sum(f(r,m)>best for m,g in c if g!=2))
    print(name,{k:sum(x<=k for x in ranks) for k in (1,3,6,8,10,12,20)},"of",len(ranks))
