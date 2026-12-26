"""cmp.py RUN... : results for each form."""
import json,sys,statistics as st
sys.path.insert(0,"C:/Users/arsat/.serene-lab/wt62/backend")
from collections import Counter
W={"absent":{"not_in_text"},"own":{"from_memory"},"spoiler":{"declined_spoiler","not_in_text"}}
def ok(r): return r["status"] in W.get(r["kind"],{"answered"})
F=["en","kn","hi","kn-en","hi-en","kn-latn","hi-latn"]
for name in sys.argv[1:]:
    rows=json.load(open(f"C:/Users/arsat/.serene-lab/runs/{name}.json",encoding="utf8")); print("==",name)
    for f in F+[None]:
        m=[r for r in rows if f is None or r["form"]==f]
        if not m: continue
        ev=[r for r in m if r["of"]]; s=[r["seconds"] for r in m if r.get("seconds")]
        made=Counter(c for r in m for n,c,_ in r.get("made",[]) if c not in("ok",))
        q=st.quantiles(s,n=20)[-1] if len(s)>1 else 0
        print(f'{f or "ALL":8} answerable+own+absent {sum(ok(r) for r in m if r["kind"]!="spoiler"):3}/{sum(r["kind"]!="spoiler" for r in m)} evid {sum(r["found"]==r["of"] for r in ev):3}/{len(ev)} calls {st.mean(r.get("calls") or 0 for r in m):.2f} p50 {st.median(s):.2f} p95 {q:.2f} INR {st.mean(r.get("inr") or 0 for r in m):.3f}',dict(made) or "")
