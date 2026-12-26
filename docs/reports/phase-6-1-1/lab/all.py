"""One selection call after the answer, for all notes. python all.py CAP SET"""
import sys; CAP,SET=sys.argv[1:3]; sys.argv=["x","v5",CAP,SET]
from ans import *
J=[i for i in its if i["use"]!="may"]; out=asyncio.run(ask([build(i) for i in J],1100))
H=[(i,o) for i,o in zip(J,out) if i["c"]]; T=(L/"prompts/c2.md").read_text(encoding="utf-8")
def msg(i,o):
    R=answer(i,o); li="\n".join([i["sel"]]+[c.quote for c in getattr(R,"citations",[])]+[getattr(R,"answer","") or ""]).strip()
    q=i["q"]+(f"\n(machine translation, names can be wrong: {i['en']})" if i["en"] and i["en"]!=i["q"] else "")
    return f"<question>\n{q}\n</question>\n\n<lines>\n{li}\n</lines>\n\n"+"\n\n".join(f'<note ref="M{n}">\n{w["words"][:400]}'+(f"\n(about: {w['about'][:200]})" if w["about"] else "")+"\n</note>" for n,w in enumerate(i["c"],1))
r=asyncio.run(ask([(T,msg(i,o)) for i,o in H],300)); I=[i for i,_ in H]
A=[[y for y in yes(o) if y<len(i["c"])] for i,o in H]; B=[[y for y in yes(x) if y<len(i["c"])] for i,x in zip(I,r)]
score(I,[a[:1] for a in A],"verdict in answer"); score(I,[b[:1] for b in B],"selection after"); score(I,[b[:1] or a[:1] for a,b in zip(A,B)],"either"); score(I,[[x for x in a if x in b][:1] for a,b in zip(A,B)],"both agree")
