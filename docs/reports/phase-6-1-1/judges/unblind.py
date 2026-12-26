import json,math,random
from collections import Counter,defaultdict
L="C:/Users/arsat/.serene-lab/"; key=json.load(open(L+"judge2-key.json")); V=[{},{}]; lang={}
for b in("alice","home"):
    for p in json.load(open(L+f"judge2/answers-{b}.json",encoding="utf-8")): lang[p["id"]]=p["language"]
    for j in(0,1):
        for x in json.load(open(L+f"judge2/verdict-{b}-{j+1}.json",encoding="utf-8")):
            for i,s in enumerate(key[x["id"]],1): V[j][x["id"],s]=x[f"answer_{i}"]["verdict"]
K=list(V[0]); print("agree",sum(V[0][k]==V[1][k] for k in K),len(K)); po=sum(V[0][k]==V[1][k] for k in K)/len(K); c=[Counter(v.values()) for v in V]; pe=sum(c[0][z]*c[1][z] for z in c[0])/len(K)**2; print("kappa",round((po-pe)/(1-pe),2))
both=lambda k,f:all(v[k]==f for v in V); any_=lambda k,f:any(v[k]==f for v in V)
for f in("ok","false","miss"): print(f,{s:(sum(both((i,s),f) for i in lang),sum(any_((i,s),f) for i in lang)) for s in("with","without")})
a=sum(both((i,"with"),"false") and not any_((i,"without"),"false") for i in lang); b=sum(both((i,"without"),"false") and not any_((i,"with"),"false") for i in lang); print("clear false only with/without",a,b)
for l in("en","kn","hi"): print(l,sum(x==l for x in lang.values()),{s:(sum(both((i,s),"false") for i in lang if lang[i]==l)) for s in("with","without")})
R=json.load(open(L+"runs/s2-C.json",encoding="utf-8"))["results"]; W=[x["seconds"] for r in R for a in r["asks"] for x in a["with_memory"] if x["status"]!="failed"]; O=[x["seconds"] for r in R for a in r["asks"] for x in a["without_memory"] if x["status"]!="failed"]
q=lambda v,p:sorted(v)[int(p*len(v))]; print("sec with",q(W,.5),q(W,.95),"without",q(O,.5),q(O,.95))
def w(k,n,z=1.96): p=k/n;d=1+z*z/n;c=p+z*z/2/n;h=z*math.sqrt(p*(1-p)/n+z*z/4/n/n); return f"{k}/{n} {p:.1%} ({(c-h)/d:.0%} to {(c+h)/d:.0%})"
for n in("A","B","C","C-first","C-second"):
    s=json.load(open(L+f"runs/s2-{n}.json",encoding="utf-8")); t=s["summary"]; a=t["answers"]; st=t["store"]
    m=[x["inr"] for r in s["results"] for q_ in r["asks"] for x in q_["with_memory"] if x.get("inr")]; own={}
    print(n,"rec",w(st["found"],st["expected"]),"prec",w(st["allowed"],st["active"]),"use",w(a["must_noted"],a["must"]),"unw",w(a["must_not_noted_wrong"],a["must_not"]),"right",w(a["notes_right"],a["notes"]),"inr",round(sum(m)/len(m),4))
# paired by reader bootstrap C-B useful
N=json.load(open(L+"sealed2/sealed2.notes.json",encoding="utf-8")); 
