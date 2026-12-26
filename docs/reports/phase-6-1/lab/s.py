import asyncio,json,sys,re,time
sys.path.insert(0,"C:/Users/arsat/.serene-lab"); from rlab import *
import rlab
name,runf,show,K=sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4]); GMIN=2; TAG=sys.argv[6] if len(sys.argv)>6 else ''; CTX=int(sys.argv[5]) if len(sys.argv)>5 else 0
run=json.load(open(LAB/f"runs/{runf}.json",encoding="utf-8")); notes={n["id"]:n for n in json.load(open(LAB/"dev/dev.notes.json",encoding="utf-8"))}
R=[x for x in rows(run,notes) if x[3]]
Q=lambda t:f"task: search result | query: {t}"; D=lambda t:f"title: none | text: {t}"
asyncio.run(english([a["question"] for _,a,_,_ in R])); T=[]
for r,a,l,c in R: T+=[Q(en(a["question"]))]+[D(x) for m,_ in c for x in (m["text"],words(r,m))]
asyncio.run(embed(T))
def rank(r,a,m): q=vec(Q(en(a["question"]))); return max(q@vec(D(m["text"])),q@vec(D(words(r,m))))
from serene_reads.ingestion import build_book, parse_file
from serene_reads.config import ROOT
P={}
for b,(f,ch) in {"alice":("alices-adventures-in-wonderland.epub",6),"home":("the-home-and-the-world.txt",4)}.items():
    d=(ROOT/"demo-books"/f).read_bytes(); pp,ff=parse_file(d,f); bb=build_book(pp,ff,d,owner_id=None)
    near=[x for x in bb.passages if x["seq"]<=bb.chapters[ch-1]["last_seq"]]; ts=[f"title: none | text: {x['content']}" for x in near]
    v=np.array(json.loads((LAB/f"runs/vectors-{hashlib.sha256(chr(10).join(ts).encode()).hexdigest()[:16]}.json").read_text())); P[b]=(near,v/np.linalg.norm(v,axis=1,keepdims=True))
def passages(r,a):
    if not CTX: return []
    near,v=P[r["book"]]; n=sum(x["seq"]<=r["limit"] for x in near); q=vec(Q(en(a["question"]))); o=np.argsort(-(v[:n]@q))[:CTX]
    return [f"<passage>\n{near[i]['content'][:700]}\n</passage>" for i in sorted(o)]
system=(LAB/f"prompts/{name}.md").read_text(encoding="utf-8")
def note(i,r,m):
    w=words(r,m); own=bare(w); about=w[len(own):].strip()
    t={"model":m["text"],"own":own,"both":f"{m['text']}\nTheir words: {own}","full":f"{m['text']}\nTheir words: {own}"+(f"\n{about}" if about else "")}[show]
    return f'<note ref="M{i}">\n{t}\n</note>'
async def main():
    s=SarvamClient(Settings()); out=[None]*len(R); nxt=[time.perf_counter()]; lat=[]; tok=[0,0]
    async def one(n):
        r,a,l,c=R[n]; c=sorted(c,key=lambda x:-rank(r,a,x[0]))[:K]
        at=max(nxt[0],time.perf_counter()); nxt[0]=at+1.02; await asyncio.sleep(at-time.perf_counter())
        user="\n\n".join(passages(r,a)+[note(i,r,m) for i,(m,_) in enumerate(c,1)]+([f"<selected>\n{a['selection']}\n</selected>"] if a.get("selection") else [])+[f"<question>\n{a['question']}\n</question>"]+([f"<answer>\n{a['with_memory'][0]['answer']}\n</answer>"] if name in ("s7","s8") else []))
        log=CallLog(); t=time.perf_counter()
        raw=await s.chat([{"role":"system","content":system},{"role":"user","content":user}],log,prompt_version="lab",max_tokens=400)
        lat.append(time.perf_counter()-t); tok[0]+=log.rows[-1]["input_tokens"]; tok[1]+=log.rows[-1]["output_tokens"]
        gr={int(m[1]):int(m[2]) for m in re.finditer(r"\bM(\d+)\W+([0-3])\b",raw)}
        yn=[int(m[1]) for m in re.finditer(r'^\W*M(\d+)\b.*\bYES\W*$',raw,re.M)]
        if 'ABOUT' in raw: hit=yn
        elif gr: hit=[i for i,g in gr.items() if g>=GMIN]
        elif "|" in raw: hit=[int(m[1]) for x in raw.splitlines() if (m:=re.match(r"\W*M(\d+)\b.*\bSAME\W*$",x))]
        else: hit=[int(x) for x in re.findall(r"\bM(\d+)\b",raw)]
        out[n]=(raw,[c[i-1] for i in hit if 0<i<=len(c)],c)
    await asyncio.gather(*(one(n) for n in range(len(R)))); await s.close()
    st=dict(must=0,stored=0,cand=0,hit=0,must_wrong=0,mn=0,mn_wrong=0,notes=0,right=0,wrong=0); bad=[]
    for (r,a,l,c),(raw,hit,cand) in zip(R,out):
        g=[x for _,x in hit]; st["notes"]+=len(g); st["right"]+=g.count(2); st["wrong"]+=g.count(0)
        if l["use"]=="must":
            st["must"]+=1; st["stored"]+=any(x==2 for _,x in c); st["cand"]+=any(x==2 for _,x in cand); st["hit"]+=2 in g; st["must_wrong"]+=0 in g
        if l["use"]=="must_not": st["mn"]+=1; st["mn_wrong"]+=0 in g
        if 0 in g or (l["use"]=="must" and any(x==2 for _,x in c) and 2 not in g): bad.append(dict(id=r["id"]+a["id"],use=l["use"],q=en(a["question"]),picked=[(m["text"],x) for m,x in hit],right=[m["text"] for m,x in c if x==2],raw=raw,why=l["why"]))
    json.dump([dict(id=r["id"]+a["id"],use=l["use"],lang=a["language"],raw=raw,cand=[(m["id"],x,float(rank(r,a,m)),m["text"]) for m,x in cand],q=en(a["question"])) for (r,a,l,c),(raw,hit,cand) in zip(R,out)],open(LAB/f"runs/raw-{name}-{runf}-{show}-{CTX}{TAG}.json","w",encoding="utf-8"),ensure_ascii=False)
    lat.sort(); print(name,runf,show,K,CTX,st,"p50 %.2f p95 %.2f"%(lat[len(lat)//2],lat[int(len(lat)*.95)]),"tokens/ask",[round(x/len(R)) for x in tok])
    json.dump(bad,open(LAB/f"runs/sel-{name}-{show}-{K}-{CTX}.json","w",encoding="utf-8"),ensure_ascii=False,indent=1)
asyncio.run(main())
