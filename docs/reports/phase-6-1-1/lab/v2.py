import sys; sys.path.insert(0,"C:/Users/arsat/.serene-lab")
from sel import *
P=(L/f"prompts/{sys.argv[1]}.md").read_text(encoding="utf-8"); qk=sys.argv[2]
sets=[("dev2/dev2","d2-B")] if "old" not in sys.argv else [("dev/dev","dev-G")]
its=[i for i in items(sets) if i["use"]!="may" and i["c"]]
asyncio.run(english(its)); t=time.time(); out=asyncio.run(ask([(P,fmt(i,qk)) for i in its])); print(sys.argv[1:],"s",round(time.time()-t))
G=[{int(a)-1:int(b) for a,b in re.findall(r"^\W*M(\d+)\b.*\b([0-3])\W*$",o or "",re.M)} for o in out]
for th in(3,2): 
    score(its,[[j for j in sorted(g,key=lambda j:(-g[j],j)) if g[j]>=th][:1] for g in G],f"best one >={th}")
    score(its,[[j for j in sorted(g,key=lambda j:(-g[j],j)) if g[j]>=th][:2] for g in G],f"best two >={th}")
if "-v" in sys.argv:
    for i,o,g in zip(its,out,G):
        lab=[c["lab"] for c in i["c"]]; y=[j for j in sorted(g,key=lambda j:(-g[j],j)) if g[j]>=2][:1]
        if (i["use"]=="must" and 2 in lab and not any(lab[j]==2 for j in y)) or any(j<len(lab) and lab[j]==0 for j in y): print(i["id"],i["style"],i["use"],i["en"][:120],"||",[(l,g.get(n),c["text"][:75]) for n,(l,c) in enumerate(zip(lab,i["c"])) if l==2 or g.get(n,0)>1])
