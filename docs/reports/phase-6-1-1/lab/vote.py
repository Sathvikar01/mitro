"""python vote.py v5 CAP SET : how stable is the second check? 0.2 against 0, and 2 or 3 votes. TH=0.63"""
import sys; from ans import *
from serene_reads.ai.sarvam import SarvamClient as SC
_p=SC._post; TEMP=[0.2]
async def post(self,*a,**kw):
    if "json" in kw and "temperature" in kw["json"]: kw["json"]={**kw["json"],"temperature":TEMP[0]}
    return await _p(self,*a,**kw)
SC._post=post
J=[i for i in its if i["use"]!="may"]; T=(L/"prompts/c2.md").read_text(encoding="utf-8"); tot={}
def msg(i,j,o):
    R=answer(i,o); li='\n'.join(c.quote for c in getattr(R,'citations',[]))+'\n'+getattr(R,'answer',''); w=i['c'][j]
    q=i['q']+(f"\n(machine translation, names can be wrong: {i['en']})" if i['en'] and i['en']!=i['q'] else '')
    return f"<question>\n{q}\n</question>\n\n<lines>\n{li.strip()}\n</lines>\n\n<note ref=\"M1\">\n{w['words'][:400]}"+(f"\n(about: {w['about'][:200]})" if w['about'] else '')+'\n</note>'
ok=lambda o: bool(re.search(r"\bYES\W*$",(o or "").strip(),re.M))
for rep in(0,1,2):
    TEMP[0]=0.2; out=asyncio.run(ask([build(i) for i in J],1100,1.05,rep))
    P=[(i,[y for y in yes(o) if y<len(i["c"])][:1],o) for i,o in zip(J,out) if i["c"]]; P=[(i,y[0],o) for i,y,o in P if y]
    jobs=[(T,msg(i,j,o)) for i,j,o in P]
    V2=[asyncio.run(ask(jobs,150,1.05,10*rep+r)) for r in(1,2,3)]
    TEMP[0]=0; Z=[asyncio.run(ask(jobs,150,1.05,1000+10*rep+r)) for r in(1,2)]
    sch={"none":[True]*len(P),"t0.2":[ok(o) for o in V2[0]],"t0.2 b":[ok(o) for o in V2[1]],"both of 2":[ok(a) and ok(b) for a,b in zip(*V2[:2])],"all 3":[all(map(ok,x)) for x in zip(*V2)],"t0":[ok(o) for o in Z[0]],"t0 b":[ok(o) for o in Z[1]]}
    for n,k_ in sch.items():
        u=sum(x and i["use"]=="must" and i["c"][j]["lab"]==2 for x,(i,j,_) in zip(k_,P)); w=sum(x and i["use"]!="must" and i["c"][j]["lab"]==0 for x,(i,j,_) in zip(k_,P)); mw=sum(x and i["use"]=="must" and i["c"][j]["lab"]==0 for x,(i,j,_) in zip(k_,P))
        t=tot.setdefault(n,[0,0,0]); t[0]+=u;t[1]+=w;t[2]+=mw; print(rep,n,u,w,mw)
    print("flips t0.2",sum(ok(a)!=ok(b) for a,b in zip(*V2[:2])),"t0",sum(ok(a)!=ok(b) for a,b in zip(*Z)),"of",len(P),"must",sum(i["use"]=="must" for i in J),"mn",sum(i["use"]!="must" for i in J))
print("TOTAL useful, wrong, wrong in must",tot)
