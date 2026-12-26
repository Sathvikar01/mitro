"""python conf.py ANSVARIANT CAP SET REP PROMPT... : a second small call only for a YES"""
import sys; from ans import *
its2=[i for i in its if i["use"]!="may"]; out=asyncio.run(ask([build(i) for i in its2],1100,1.05,rep))
H=[(i,[y for y in yes(o) if y<len(i["c"])][:1]) for i,o in zip(its2,out) if i["c"]]; P=[(a,i,y[0]) for a,(i,y) in enumerate(H) if y]
score([i for i,_ in H],[y for _,y in H],"no check"); print("checks",len(P),"of",len(its2))
for name in sys.argv[5:]:
    f=L/f"prompts/{name}.md"; f=f if f.exists() else Path("C:/Users/arsat/.t3/worktrees/s-B/backend/serene_reads/prompts")/f"{name}.md"; T=f.read_text(encoding="utf-8")
    def msg(i,j,pas=False):
        if name[0]=='c':
            R=answer(i,out[its2.index(i)]); li='\n'.join(c.quote for c in getattr(R,'citations',[]))+'\n'+getattr(R,'answer','')
            w=i['c'][j]; q=i['q']+(f"\n(machine translation, names can be wrong: {i['en']})" if i['en'] and i['en']!=i['q'] else '')
            return f"<question>\n{q}\n</question>\n\n<lines>\n{li.strip()}\n</lines>\n\n<note ref=\"M1\">\n{w['words'][:400]}"+(f"\n(about: {w['about'][:200]})" if w['about'] else '')+'\n</note>'
        x={**i,"c":[i["c"][j]]}; x["c"][0]={"text":i["c"][j]["text"],"words":i["c"][j]["words"]+(f'\n(about: {i["c"][j]["about"][:200]})' if i["c"][j]["about"] else "")}
        return fmt(x,"both")
    r=asyncio.run(ask([(T,msg(i,j)) for _,i,j in P],150)); ok=[bool(re.search(r"\bYES\W*$",(o or "").strip(),re.M)) or (o or "").strip().upper().startswith("YES") for o in r]
    keep={a for (a,_,_),k_ in zip(P,ok) if k_}; score([i for i,_ in H],[y if a in keep else [] for a,(_,y) in enumerate(H)],name)
    if "-v" in sys.argv[0:1]: pass
    for (a,i,j),k_,o in zip(P,ok,r):
        if (i["c"][j]["lab"]==2)!=k_ and i["c"][j]["lab"]!=1: print("  ","kept wrong" if k_ else "lost good",i["id"],i["style"],i["use"],i["en"][:80] or i["q"][:80],"|",i["c"][j]["text"][:100],"|",(o or "")[:140].replace("\n"," // "))
