"""Offline retrieval lab: ranks the stored memories of a run for each question, with several texts and scores."""
import asyncio, json, sys, hashlib
from pathlib import Path
import numpy as np
sys.path.insert(0, "."); 
from serene_reads.ai.sarvam import SarvamClient, CallLog
from serene_reads.ai import retrieval
from serene_reads.config import Settings
LAB=Path("C:/Users/arsat/.serene-lab"); C=LAB/"runs/emb.json"
cache=json.loads(C.read_text(encoding="utf-8")) if C.exists() else {}
async def embed(texts):
    todo=[t for t in dict.fromkeys(texts) if t not in cache]
    if todo:
        s=SarvamClient(Settings())
        for i in range(0,len(todo),40):
            for t,v in zip(todo[i:i+40], await s.embed(todo[i:i+40],CallLog())): cache[t]=[round(x,5) for x in v]
        await s.close(); C.write_text(json.dumps(cache,ensure_ascii=False),encoding="utf-8")
async def english(texts):
    todo=[t for t in dict.fromkeys(texts) if not retrieval.is_english(t) and "EN|"+t not in cache]
    if todo:
        s=SarvamClient(Settings())
        out=await asyncio.gather(*(s.to_english(t,CallLog()) for t in todo))
        for t,e in zip(todo,out): cache["EN|"+t]=e
        await s.close(); C.write_text(json.dumps(cache,ensure_ascii=False),encoding="utf-8")
def en(t): return t if retrieval.is_english(t) else cache["EN|"+t]
def vec(t): v=np.array(cache[t]); return v/np.linalg.norm(v)
def words(r,m): 
    # own words of the evidence: "type: text (about the words: ...)"
    out=[]
    for k in m["evidence"]:
        w=r["words"].get(f"{k} (corrected later)") or r["words"].get(k)
        if w: out.append(w.split(": ",1)[1])
    return " / ".join(out)
def bare(w): return w.split(' (about the words:')[0]
def rows(run,notes):
    for r in run["results"]:
        lab={a["id"]:a for a in notes[r["id"]]["asks"]}
        act=[m for m in r["memories"] if m["status"]=="active"]
        for a in r["asks"]:
            l=lab[a["id"]]; c=[]
            for m in act:
                e=set(m["evidence"]); c.append((m, 2 if e&set(l["relevant"]) else 1 if e&set(l["tolerated"]) else 0))
            yield r,a,l,c
