"""Consolidation only: keeps each raw reply and why a proposal was refused. python dlab.py CODE OUT [batch]"""
import sys,json,asyncio
from pathlib import Path
LAB="C:/Users/arsat/.serene-lab"
sys.path.insert(0,"C:/Users/arsat/.t3/projects/serene-reads/backend/scripts/.."); sys.path.insert(0,sys.argv[1]+"/backend")
import importlib.util
from scripts import memory_eval
spec=importlib.util.spec_from_file_location("memory_lab","C:/Users/arsat/.t3/projects/serene-reads/backend/scripts/memory_lab.py"); lab=importlib.util.module_from_spec(spec); spec.loader.exec_module(lab)
from serene_reads.memory import dream,gate
if len(sys.argv)>3: dream.BATCH_EVENTS=int(sys.argv[3]) or 24
LOG=[]
p0=dream._propose; s0=dream._screen
async def propose(sarvam,log,batch):
    chat=sarvam.chat; raws=[]
    async def c(*a,**k): r=await chat(*a,**k); raws.append(r); return r
    class S: pass
    s=S(); s.chat=c
    try: return await p0(s,log,batch)
    finally: LOG.append({"run":str(batch.run_id),"prompt":dream.user_message(batch),"raw":raws})
def screen(proposals,batch):
    d,r=s0(proposals,batch); LOG.append({"run":str(batch.run_id),"rejected":[(q.action,q.kind,q.quotes,q.text,why) for q,why in r]}); return d,r
dream._propose=propose; dream._screen=screen
cases=json.loads(Path(LAB+"/"+(sys.argv[4] if len(sys.argv)>4 else "dev/dev")+".json").read_text(encoding="utf-8")); notes={n["id"]:n for n in json.loads(Path(LAB+"/"+(sys.argv[4] if len(sys.argv)>4 else "dev/dev")+".notes.json").read_text(encoding="utf-8"))}
res=asyncio.run(lab.run(cases,1,{"--stores"}),loop_factory=asyncio.SelectorEventLoop)
s=lab.score(res,notes); print(sys.argv[2:],s["store"],s["rejected"],s["costs"],s["problems"],s["consolidation_seconds"])
Path(f"{LAB}/runs/{sys.argv[2]}.json").write_text(json.dumps({"summary":s,"results":res,"log":LOG},ensure_ascii=False,indent=1,default=str),encoding="utf-8")
