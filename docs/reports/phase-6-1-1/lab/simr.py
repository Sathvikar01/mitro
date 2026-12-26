"""python simr.py CAP SET : how well similarity routes the questions"""
import sys; sys.argv=["x","base",sys.argv[1],sys.argv[2]]
from ans import *; import math; from statistics import mean
EF=L/"runs/emb-r.json"; E=json.loads(EF.read_text(encoding="utf-8")) if EF.exists() else {}
Q=lambda t:"task: search result | query: "+t; D=lambda t:"title: none | text: "+t; S=lambda t:"task: sentence similarity | query: "+t
def go(ts):
    ts=[t for t in dict.fromkeys(ts) if t not in E]
    async def f():
        s=SarvamClient(Settings())
        for i in range(0,len(ts),50):
            for t,v in zip(ts[i:i+50],await s.embed(ts[i:i+50],CallLog())): E[t]=v if isinstance(v,list) else json.loads(v)
        await s.close()
    asyncio.run(f()); EF.write_text(json.dumps(E),encoding="utf-8")
J=[i for i in its if i["c"]]
go([x for i in J for x in (Q(i["q"]),Q(i["en"] or i["q"]),S(i["q"]),S(i["en"] or i["q"]))]+[g(c[t]) for i in J for c in i["c"] for t in("text","words") for g in(D,S)])
NV={}
def V(t):
    if t not in NV: n=math.sqrt(sum(x*x for x in E[t])); NV[t]=[x/n for x in E[t]]
    return NV[t]
dot=lambda a,b:sum(x*y for x,y in zip(a,b))
F={}
for n,qf,cf in[("q-text",lambda i:Q(i["q"]),lambda c:D(c["text"])),("en-text",lambda i:Q(i["en"] or i["q"]),lambda c:D(c["text"])),("q-words",lambda i:Q(i["q"]),lambda c:D(c["words"])),("en-words",lambda i:Q(i["en"] or i["q"]),lambda c:D(c["words"])),("S q-text",lambda i:S(i["q"]),lambda c:S(c["text"])),("S en-text",lambda i:S(i["en"] or i["q"]),lambda c:S(c["text"])),("S q-words",lambda i:S(i["q"]),lambda c:S(c["words"])),("S en-words",lambda i:S(i["en"] or i["q"]),lambda c:S(c["words"]))]:
    F[n]=[[float(dot(V(qf(i)),V(cf(c)))) for c in i["c"]] for i in J]
F["max4"]=[[max(x) for x in zip(*(F[n][a] for n in list(F)[:4]))] for a in range(len(J))]
F["mean8"]=[[sum(x)/8 for x in zip(*(F[n][a] for n in list(F)[:8]))] for a in range(len(J))]
for n,f in F.items():
    pos=[f[a][b] for a,i in enumerate(J) for b,c in enumerate(i["c"]) if c["lab"]==2 and i["use"]=="must"]; neg=[f[a][b] for a,i in enumerate(J) for b,c in enumerate(i["c"]) if c["lab"]==0]
    auc=mean(sum(p>y for y in neg)/len(neg) for p in pos); top=[max(x) for x in f]
    must=[max(f[a][b] for b,c in enumerate(i["c"]) if c["lab"]==2) for a,i in enumerate(J) if i["use"]=="must" and any(c["lab"]==2 for c in i["c"])]
    r=[]
    for rec in(1,.95,.9,.8):
        th=sorted(must)[int(round((1-rec)*len(must)))]; r.append((rec,round(th,3),round(mean([t>=th for t in top]),2),round(mean([sum(y>=th for y in x) for x in f]),2)))
    mn=max(max(f[a]) for a,i in enumerate(J) if i["use"]=="must_not"); print(f"{n:10} AUC {auc:.3f} above every must_not {sum(m>mn for m in must)}/{len(must)}  recall,limit,questions kept,notes kept:",r)
