"""python ans.py VARIANT CAP CASEDIR/NAME [rep] [-v]: the verdict for each note inside the answer call. VARIANT: base | a file in prompts/ with the part text"""
import sys; sys.path.insert(0,"C:/Users/arsat/.serene-lab")
from sel import *
from types import SimpleNamespace as NS
from serene_reads.ai import answers as A, validation as V, prompts as PR
var,cap,cset=sys.argv[1:4]; rep=int(sys.argv[4]) if len(sys.argv)>4 and sys.argv[4].isdigit() else 0
d=json.loads((L/f"runs/{cap}.json").read_text(encoding="utf-8"))
N={r["id"]:r for r in json.loads((L/f"{cset}.notes.json").read_text(encoding="utf-8"))}
its=[]
for r in d["results"]:
    m={x["id"]:x for x in r["memories"]}
    for q in r["asks"]:
        c=d["cap"][r["id"]][q["id"]]; l=next(z for z in N[r["id"]]["asks"] if z["id"]==q["id"]); rel,tol=set(l["relevant"]),set(l["tolerated"]); C=[]
        for x in c.get("c",[]):
            e=k(m[x["id"]]["evidence"]) if x["id"] in m else set(); C.append({**x,"lab":2 if e&rel else 1 if e&tol else 0})
        its.append({"id":r["id"]+q["id"],"style":q.get("style",q["language"]),"use":l["use"],"q":q["question"],"sel":q.get("selection") or "","en":(c.get("en") or "").split("\n")[0],"c":C,"p":c["passages"],"own":c["own"],"w":c["wishes"],"lang":c["lang"],"route":c["route"],"s":c["selected"]})
if os.environ.get("TH"):
    import math; _E=json.loads((L/"runs/emb-r.json").read_text(encoding="utf-8")); _n=lambda v:[x/math.sqrt(sum(y*y for y in v)) for x in v]; _c={}
    def _v(t):
        if t not in _c: _c[t]=_n(_E[t])
        return _c[t]
    for it in its:
        if not it["own"]: it["c"]=[c for c in it["c"] if sum(a*b for a,b in zip(_v("task: search result | query: "+(it["q"] if os.environ.get("QV") else it["en"] or it["q"])),_v("title: none | text: "+c["text"])))>=float(os.environ["TH"])]
def build(it):
    wish=[NS(wish=True,text=t) for t in it["w"]]; pv=PR.MEMORY_ANSWER_PROMPT if wish else PR.ANSWER_PROMPT
    sysm=A.answer_system_prompt(it["route"],it["lang"],pv,any(A.asks_for_example(w.text) for w in wish))
    usr=A._user_message(it["q"],[(None,t) for t in it["s"]],[NS(chapter_title="",content=t) for _,t in it["p"]],wish)
    if var.startswith("v5") and it["c"]:
        n,sc=PR.LANGUAGES[it["lang"]]; ex=any(A.asks_for_example(w.text) for w in wish); sh=PR.SHAPES[it["route"]].format(language=n)+(". Then one more sentence: the example or comparison that the <wish> asks for" if ex else "")
        sysm=(L/f"prompts/answer_{var}.md").read_text(encoding="utf-8").format(language=n,script=sc,task=PR.TASKS[it["route"]].format(language=n),shape=sh)
    elif var!="base" and it["c"]:
        rules,part=(L/f"prompts/{var}.md").read_text(encoding="utf-8").split("=====\n")
        head,_,tail=sysm.rpartition("\nEND\n"); sysm=head.replace("Reply with these","Reply with the") .replace("Choose one STATUS",rules+"\nChoose one STATUS",1)+"\n"+part.split("-----\n")[0]+"END\n"+tail+"\n"+part.split("-----\n")[1]
    if var!="base" and it["c"]:
        notes="\n\n".join(f'<note ref="M{i}">\n{A._inert(c["words"][:400])}'+(f'\n(about: {c["about"][:200]})' if c["about"] else "")+"\n</note>" for i,c in enumerate(it["c"],1))
        a,b,c=usr.rpartition("<question>"); en=f"\n(machine translation, names can be wrong: {it['en']})" if it["en"] and it["en"]!=it["q"] else ""
        usr=a+notes+"\n\n"+b+c.replace("\n</question>",en+"\n</question>")
    return sysm,usr
def yes(o): return [int(a)-1 for a in re.findall(r"^\W*M(\d+)\b.*\bYES\W*$",o or "",re.M|re.I)]
def answer(it,o):
    o=re.sub(r"\n\W*NOTES:.*?(?=\nEND|\Z)","",o or "",flags=re.S)
    if var.startswith("v5") and "from_memory" in o[:40]: return NS(status="from_memory",answer="")
    try: return V.check_answer(o,{f"P{i}":t for i,(_,t) in enumerate(it["p"],1)},it["lang"],bool(it["w"]) and not (var.startswith("v5") and it["c"]),False)
    except V.InvalidAnswer as e: return str(e)
if __name__=="__main__":
    J=[i for i in its if i["use"]!="may"]; t=time.time(); out=asyncio.run(ask([build(i) for i in J],1100,1.05,rep)); print("s",round(time.time()-t))
    Y=[yes(o) for o in out]; H=[(i,y) for i,y in zip(J,Y) if i["c"]]
    score([i for i,_ in H],[y for _,y in H],"all yes"); score([i for i,_ in H],[y[:1] for _,y in H],"first yes")
    R=[answer(i,o) for i,o in zip(J,out)]; print(Counter(getattr(r,"status",None) or r[:60] for r in R), "verdict lines ok",sum(len(re.findall(r"\b(?:YES|NO)\W*$",o or "",re.M))==len(i["c"]) for i,o in zip(J,out)),len(J))
    if "-v" in sys.argv:
        for i,o,y in zip(J,out,Y):
            lab=[c["lab"] for c in i["c"]]
            if (i["use"]=="must" and 2 in lab and not any(lab[j]==2 for j in y[:1] if j<len(lab))) or any(lab[j]==0 for j in y[:1] if j<len(lab)): print(i["id"],i["use"],i["own"],i["q"][:80],lab,"|",(o or "").split("NOTES:")[-1].replace("\n"," // ")[:380])
