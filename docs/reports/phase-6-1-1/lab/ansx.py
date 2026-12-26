import sys; from ans import *
J=[i for i in its if i["use"]!="may"]; out=asyncio.run(ask([build(i) for i in J],1100,1.05,rep))
bad=[(i,o) for i,o in zip(J,out) if isinstance(answer(i,o),str)]
print(Counter((bool(i["w"]),(o or "")[-12:].replace("\n","/")) for i,o in bad)); print(bad[0][1][:1500]); print(Counter(bool(i["w"]) for i in J))
print("---WRONG")
for i,o in zip(J,out):
    y=[j for j in yes(o)[:1] if j<len(i["c"])]
    if any(i["c"][j]["lab"]==0 for j in y): print(i["id"],i["use"],"|",i["en"][:130] or i["q"][:130],"|",i["c"][y[0]]["words"][:260].replace("\n"," "),"\n")
