"""python capture.py CODE CASEDIR/NAME OUT : consolidate, then save passages and candidates of each question. No answer calls."""
import sys,json,asyncio,importlib.util
from pathlib import Path
from collections import Counter
LAB="C:/Users/arsat/.serene-lab"; M="C:/Users/arsat/.t3/projects/serene-reads/backend/scripts/memory_lab.py"
sys.path[:0]=[sys.argv[1]+"/backend"]
from scripts import memory_eval
spec=importlib.util.spec_from_file_location("memory_lab",M); lab=importlib.util.module_from_spec(spec); spec.loader.exec_module(lab)
from serene_reads.ai import answers
from serene_reads.ai.sarvam import SarvamClient,SarvamError
CAP={}
g0=answers._generate; r0=answers._recall
async def gen(db,sarvam,log,reader,book,question,route,selected,passages,memories,limit,finished,*,budget):
    CAP.setdefault((str(reader),question.text),{}).update(passages=[(p.seq,p.content) for p in passages],selected=[w for _,w in selected],route=route,wishes=[m.text for m in memories if m.wish],lang=question.answer_language)
    raise answers.ApiError(503,"captured","captured")
async def rec(conn,reader,book,limit,query,language,about):
    f=await r0(conn,reader,book,limit,query,language,about)
    CAP.setdefault((str(reader),"last"),{}).update(c=[{"id":str(m.id),"text":m.text,"words":m.words,"about":m.about} for m in f if not m.wish],own=about,en=query.english)
    return f
answers._generate=gen; answers._recall=rec
async def pick(*a,**k): return []
answers.pick=pick
ask0=lab.Reader.ask
OUT={}
async def ask(self,a,sarvam):
    if a["id"] not in OUT.setdefault(self.scenario["id"],{}):
        r=await ask0(self,a,sarvam)
        d=dict(CAP.pop((str(self.reader),"last"),{}),**CAP.pop((str(self.reader),a["question"]),{})); OUT[self.scenario["id"]][a["id"]]=d
        return r
    return await ask0(self,a,sarvam)
lab.Reader.ask=ask
if __name__=="__main__":
    c=sys.argv[2]; cases=json.loads(Path(f"{LAB}/{c}.json").read_text(encoding="utf-8"))
    res=asyncio.run(lab.run(cases,1,set()),loop_factory=asyncio.SelectorEventLoop)
    Path(f"{LAB}/runs/{sys.argv[3]}.json").write_text(json.dumps({"results":res,"cap":OUT},ensure_ascii=False,indent=1,default=str),encoding="utf-8"); print(len(OUT),sum(len(v) for v in OUT.values()),Counter(tuple(sorted(x)) for v in OUT.values() for x in v.values()).most_common(3))
