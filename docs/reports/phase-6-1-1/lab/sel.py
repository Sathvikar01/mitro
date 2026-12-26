"""Offline selection lab. Items = questions with the six candidates that recall gave. Cached model replies.
functions: items(sets), run(prompt, items, build, max_tokens), score"""
import asyncio,json,os,sys,re,time,hashlib
from pathlib import Path
from collections import Counter,defaultdict
sys.path.insert(0,"C:/Users/arsat/.t3/projects/serene-reads/backend"); os.chdir("C:/Users/arsat/.t3/projects/serene-reads/backend")
from serene_reads.ai.sarvam import SarvamClient, CallLog, SarvamError
from serene_reads.ai import retrieval
from serene_reads.config import Settings
L=Path("C:/Users/arsat/.serene-lab"); CF=L/"runs/sel-cache.json"
cache=json.loads(CF.read_text(encoding="utf-8")) if CF.exists() else {}
k=lambda e:{x.removeprefix("correction:") for x in e}
def words(r,m):
    out=[]
    for e in m["evidence"]:
        w=r["words"].get(e)
        if w: out.append(w.split(": ",1)[1])
    return " / ".join(out)
def items(which):
    out=[]
    for c,run in which:
        S={s["id"]:s for s in json.loads((L/f"{c}.json").read_text(encoding="utf-8"))}; N={n["id"]:n for n in json.loads((L/f"{c}.notes.json").read_text(encoding="utf-8"))}
        for r in json.loads((L/f"runs/{run}.json").read_text(encoding="utf-8"))["results"]:
            m={x["id"]:x for x in r["memories"] if x["status"]=="active"}
            for q,a in zip(S[r["id"]]["asks"],r["asks"]):
                l=next(z for z in N[r["id"]]["asks"] if z["id"]==q["id"]); w=next((w for w in a["with_memory"] if w["status"]!="failed"),None)
                if not w: continue
                rel,tol=set(l["relevant"]),set(l["tolerated"]); C=[]
                for i in w["shown"]:
                    if i in m:
                        x=m[i]; e=k(x["evidence"]); C.append({"text":x["text"],"words":words(r,x),"kind":x["kind"],"lab":2 if e&rel else 1 if e&tol else 0})
                out.append({"id":r["id"]+q["id"],"style":q.get("style",q["language"]),"use":l["use"],"q":q["question"],"sel":q.get("selection") or "","c":C,"noted":[m[i]["text"] for i in w["noted"] if i in m]})
    return out
async def english(its):
    s=SarvamClient(Settings())
    todo=[t for t in {i["q"]+("\n"+i["sel"] if i["sel"] else "") for i in its} if not retrieval.is_english(t) and "EN|"+t not in cache]
    old=json.loads((L/"runs/emb.json").read_text(encoding="utf-8"))
    for t in todo:
        if "EN|"+t in old: cache["EN|"+t]=old["EN|"+t]
    todo=[t for t in todo if "EN|"+t not in cache]
    for t,e in zip(todo,await asyncio.gather(*(s.to_english(t,CallLog()) for t in todo))): cache["EN|"+t]=e
    await s.close(); save()
    for i in its:
        t=i["q"]+("\n"+i["sel"] if i["sel"] else ""); i["en"]=(t if retrieval.is_english(t) else cache["EN|"+t]).split("\n")[0]
def save(): CF.write_text(json.dumps(cache,ensure_ascii=False),encoding="utf-8")
async def ask(jobs,max_tokens=150,pace=1.05,rep=0):
    """jobs: list of (system,user) -> list of replies"""
    s=SarvamClient(Settings()); keys=[hashlib.sha1(json.dumps([a,b,max_tokens,rep]).encode()).hexdigest() for a,b in jobs]; n=0
    async def one(key,a,b,wait):
        await asyncio.sleep(wait)
        for _ in range(3):
            try: cache[key]=await s.chat([{"role":"system","content":a},{"role":"user","content":b}],CallLog(),prompt_version="lab",max_tokens=max_tokens); return
            except SarvamError as e: await asyncio.sleep(5)
        cache[key]=None
    T=[]
    for key,(a,b) in zip(keys,jobs):
        if cache.get(key) is None: T.append(one(key,a,b,n*pace)); n+=1
    await asyncio.gather(*T); await s.close(); save(); return [cache[x] for x in keys]
def fmt(it,q="en",orig=True):
    p=[]
    for i,c in enumerate(it["c"],1):
        p.append(f'<note ref="M{i}">\n{c["text"]}\nTheir words: {c["words"][:400]}\n</note>')
    if it["sel"]: p.append(f"<selected>\n{it['sel']}\n</selected>")
    text=it["q"]+("\n(machine translation, names can be wrong: "+it["en"]+")" if q=="both" and it["en"]!=it["q"] else "") if q in("q","both") else it[q]
    p.append(f"<question>\n{text}\n</question>"); return "\n\n".join(p)
def score(its,sel,name):
    """sel: list of chosen index lists"""
    T=defaultdict(Counter)
    for it,x in zip(its,sel):
        for g in("all",it["style"]):
            t=T[g]; lab=[it["c"][j]["lab"] for j in x if j<len(it["c"])]
            if it["use"]=="must": t["must"]+=1; t["cand"]+=any(c["lab"]==2 for c in it["c"]); t["used"]+=2 in lab; t["mustwrong"]+=0 in lab
            elif it["use"]=="must_not": t["mn"]+=1; t["wrong"]+=bool(lab) and 0 in lab
    print(name," ".join(f"{g}: {t['used']}/{t['cand']}({t['must']}) w{t['wrong']}/{t['mn']}+{t['mustwrong']}" for g,t in T.items()))
