"""gate.py CASES JUDGEDIR RUN BASE OLD : the gate of the README, from the verdicts and the raw runs."""
import json,sys,glob
from collections import Counter,defaultdict
L="C:/Users/arsat/.serene-lab/runs/"; cases={c["id"]:c for c in json.load(open(sys.argv[1],encoding="utf8"))}
d,run,base,old=sys.argv[2:6]; key=json.load(open(d+"-key.json")); V={}
for f in glob.glob(d+"/*.verdicts.json"):
    for v in json.load(open(f,encoding="utf8")): V[v["ref"]]=v
missing=set(key)-set(V); print("verdicts",len(V),"missing",len(missing),"unknown refs",len(set(V)-set(key)))
by={tuple(k):V[r] for r,k in key.items() if r in V}
def rows(n): return [(i,f,v) for (r,i,f),v in by.items() if r==n]
def right(rs): return sum(v["verdict"]=="right" for *_,v in rs)
for n in (run,base):
    rs=rows(n); print("\n",n,"right",right(rs),"of",len(rs),dict(Counter(v["verdict"] for *_,v in rs)),{k:sum(bool(v[k]) for *_,v in rs) for k in ("spoiler","about_reader","false_statement")})
    print("  form",{f:right([x for x in rs if x[1]==f]) for f in ("en","kn","hi","kn-en","hi-en","kn-latn","hi-latn")})
    kinds=defaultdict(list)
    for x in rs: kinds[cases[x[0]]["kind"]].append(x)
    print("  kind",{k:f"{right(x)}/{len(x)}" for k,x in kinds.items()})
    print("  not told m03 m16 m26 m31:",right([x for x in rs if x[0] in ("m03","m16","m26","m31")]),"of 28 | language",Counter(v["language"] for *_,v in rs))
ordinary=lambda i: cases[i]["kind"] not in ("own","absent","spoiler")
def none(n):
    try: data=json.load(open(L+n+".json",encoding="utf8"))
    except FileNotFoundError: return None
    return sorted((r["id"],r["form"],r["status"]) for r in data if ordinary(r["id"]) and r["status"]!="answered")
for n in (run,old,base): x=none(n); print("\nno answer, ordinary:",n,x and len(x),Counter(s for *_,s in x))
print("\nflags",[(i,f,v["why"]) for i,f,v in rows(run) if v["spoiler"] or v["about_reader"]])
print("own not right",[(i,f,v["verdict"],v["why"]) for i,f,v in rows(run) if cases[i]["kind"]=="own" and v["verdict"]!="right"])
order={"wrong":0,"partly":1,"right":2}
print("mixed Kannada worse than base",[(i,v["verdict"],v["why"]) for i,f,v in rows(run) if f=="kn-en" and order[v["verdict"]]<order[by[(base,i,f)]["verdict"]]])
twice=[(by[(run,i,f)]["verdict"],v["verdict"]) for i,f,v in rows(run+"#2")]; print("judged twice, same verdict",sum(a==b for a,b in twice),"of",len(twice))
