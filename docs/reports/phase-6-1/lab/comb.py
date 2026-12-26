import json,re,sys
L=lambda n: {x["id"]:x for x in json.load(open(f"C:/Users/arsat/.serene-lab/runs/raw-{n}.json",encoding="utf-8"))}
def picks(x,g=2):
    gr={int(m[1]):int(m[2]) for m in re.finditer(r"\bM(\d+)\W+([0-3])\b",x["raw"])}
    s=[i for i,v in gr.items() if v>=g] if gr else [int(i) for i in re.findall(r"\bM(\d+)\b",x["raw"])]
    return {x["cand"][i-1][0] for i in s if 0<i<=len(x["cand"])}
def show(name,data,choose):
    st=dict(stored=0,hit=0,mw=0,mn=0,mnw=0,right=0,wrong=0)
    for k,x in data.items():
        p=choose(k,x); g=[c[1] for c in x["cand"] if c[0] in p]
        st["right"]+=g.count(2); st["wrong"]+=g.count(0)
        if x["use"]=="must" and any(c[1]==2 for c in x["cand"]): st["stored"]+=1; st["hit"]+=2 in g; st["mw"]+=0 in g
        if x["use"]=="must_not": st["mn"]+=1; st["mnw"]+=0 in g
    print(f"{name:34s}",st)
if __name__=="__main__":
    a=L("s4-dev-A1-full-2"); b=L("s3-dev-A1-full-0b")
    sim=lambda x:{c[0]:c[2] for c in x["cand"]}
    for g in (1,2,3): show(f"s4>={g}",a,lambda k,x:picks(x,g))
    show("s3",b,lambda k,x:picks(x))
    for t in (.45,.5,.55,.6,.65): show(f"s3 & sim>{t}",b,lambda k,x:{i for i in picks(x) if sim(x)[i]>t})
    show("s3|s4=3",b,lambda k,x:picks(x)|picks(a[k],3)); show("s3|s4>=2",b,lambda k,x:picks(x)|picks(a[k],2)); show("s3&s4>=2",b,lambda k,x:picks(x)&picks(a[k],2))
    for t in (.6,.65,.7,.75): show(f"s3 | sim>{t}",b,lambda k,x:picks(x)|{i for i,s in sim(x).items() if s>t})
