import asyncio,json,sys
sys.path.insert(0,"C:/Users/arsat/.serene-lab"); from rlab import *
import rlab
run=json.load(open(LAB/"runs/dev-A1.json",encoding="utf-8")); notes={n["id"]:n for n in json.load(open(LAB/"dev/dev.notes.json",encoding="utf-8"))}
R=list(rows(run,notes))
Q=lambda t:f"task: search result | query: {t}"; D=lambda t:f"title: none | text: {t}"; S=lambda t:f"task: sentence similarity | query: {t}"
asyncio.run(english([a["question"] for _,a,_,_ in R]+[bare(words(r,m)) for r,_,_,c in R for m,_ in c]))
T=[]
for r,a,l,c in R:
    q=a["question"]; T+=[Q(q),Q(en(q)),S(en(q))]
    for m,_ in c: w=words(r,m); T+=[D(m["text"]),D(bare(w)),D(w),D(en(bare(w))),S(m["text"]),S(en(bare(w)))]
asyncio.run(embed(T)); print(len(cache))
sel=lambda a:(" "+a["selection"]) if a.get("selection") else ""
scorers={
 "base: q~model text":lambda r,a,m:vec(Q(a["question"]))@vec(D(m["text"])),
 "qen~model text":lambda r,a,m:vec(Q(en(a["question"])))@vec(D(m["text"])),
 "q~own words":lambda r,a,m:vec(Q(a["question"]))@vec(D(bare(words(r,m)))),
 "q~own+about":lambda r,a,m:vec(Q(a["question"]))@vec(D(words(r,m))),
 "qen~own en":lambda r,a,m:vec(Q(en(a["question"])))@vec(D(en(bare(words(r,m))))),
 "sts en~model":lambda r,a,m:vec(S(en(a["question"])))@vec(S(m["text"])),
 "sts en~own en":lambda r,a,m:vec(S(en(a["question"])))@vec(S(en(bare(words(r,m))))),
}
scorers["max(model,own+about) qen"]=lambda r,a,m:max(vec(Q(en(a["question"])))@vec(D(m["text"])),vec(Q(en(a["question"])))@vec(D(words(r,m))))
scorers["mean4"]=lambda r,a,m:np.mean([scorers[k](r,a,m) for k in ("base: q~model text","qen~model text","q~own+about","qen~own en")])
for n,f in scorers.items():
    hit={1:0,3:0,6:0,8:0,10:0}; must=0; pos=[];neg=[]; top_must=[];top_not=[]
    for r,a,l,c in R:
        s=sorted(((f(r,a,m),g) for m,g in c),key=lambda x:-x[0])
        pos+=[x for x,g in s if g==2]; neg+=[x for x,g in s if g==0]
        if l["use"]=="must" and any(g==2 for _,g in s):
            must+=1; top_must.append(max(x for x,g in s if g==2))
            for k in hit: hit[k]+=any(g==2 for _,g in s[:k])
        if l["use"]=="must_not" and s: top_not.append(s[0][0])
    pos,neg=np.array(pos),np.array(neg); auc=np.mean([(neg<p).mean()+.5*(neg==p).mean() for p in pos])
    tn=np.array(top_not); tm=np.array(top_must)
    print(f"{n:28s} auc={auc:.3f} hit@k of {must}: {hit}  must recall at 0/5%/10%/20% false: ",[int((tm>np.quantile(tn,1-x)).sum()) for x in (0.001,.05,.1,.2)])
