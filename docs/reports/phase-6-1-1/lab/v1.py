import sys; sys.path.insert(0,"C:/Users/arsat/.serene-lab")
from sel import *
P=(L/f"prompts/{sys.argv[1]}.md").read_text(encoding="utf-8"); qk=sys.argv[2] if len(sys.argv)>2 else "en"
its=[i for i in items([("dev2/dev2","d2-B")]) if i["use"]!="may" and i["c"]]
asyncio.run(english(its)) 
t=time.time(); out=asyncio.run(ask([(P,fmt(i,qk)) for i in its])); print("s",round(time.time()-t))
def yes(o): return [int(a)-1 for a in re.findall(r"^\W*M(\d+)\b.*\bYES\W*$",o or "",re.M|re.I)]
Y=[yes(o) for o in out]; score(its,Y,"all yes"); score(its,[y[:1] for y in Y],"closest yes")
score(its,[[j for j,c in enumerate(i["c"]) if c["text"] in i["noted"]] for i in its],"phase 6.1")
if "-v" in sys.argv:
    for i,o,y in zip(its,out,Y):
        lab=[c["lab"] for c in i["c"]]
        if (i["use"]=="must" and 2 in lab and not any(lab[j]==2 for j in y if j<len(lab))) or any(lab[j]==0 for j in y if j<len(lab)): print(i["id"],i["use"],i["en"][:110],lab,"|",(o or "").replace("\n"," // ")[:420])
print(out[0])
