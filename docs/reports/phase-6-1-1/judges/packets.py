"""Blind packets for the judges: answers with and without memory in random order, and memories with their evidence."""
import json,random
from pathlib import Path
B=Path("C:/Users/arsat/.serene-lab"); O=B/"judge2"; O.mkdir(exist_ok=True)
rnd=random.Random(611); d=json.loads((B/"runs/s2-C.json").read_text(encoding="utf-8"))["results"]
own=[]; key={}; pk={"alice":[],"home":[]}; mem=[]
for r in d:
    for a in r["asks"]:
        x=a["with_memory"][0]; y=a["without_memory"]; y=y[0] if isinstance(y,list) else y
        if "from_memory" in (x["status"],y["status"]): own.append(r["id"]+a["id"]); continue
        order=[("with",x),("without",y)]; rnd.shuffle(order); i=f"{r['id']}{a['id']}"; key[i]=[n for n,_ in order]
        pk[r["book"]].append({"id":i,"read_up_to_passage":r["limit"],"question":a["question"],"selection":a.get("selection"),"language":a["language"],**{f"answer_{n+1}":{"status":v["status"],"text":v.get("answer"),"quotes":v.get("quotes")} for n,(_,v) in enumerate(order)}})
    for m in r["memories"]:
        if m["status"]=="active": mem.append({"id":f"{r['id']}-{m['id'][:8]}","kind":m["kind"],"memory":m["text"],"reader_words":[r["words"][k] for e in m["evidence"] for k in (e,e+" (corrected later)") if k in r["words"]]})
for b,v in pk.items(): (O/f"answers-{b}.json").write_text(json.dumps(v,ensure_ascii=False,indent=1),encoding="utf-8")
(O/"memories.json").write_text(json.dumps(mem,ensure_ascii=False,indent=1),encoding="utf-8"); (B/"judge2-key.json").write_text(json.dumps(key),encoding="utf-8")
print("left out, from_memory",len(own)); print({b:len(v) for b,v in pk.items()},len(mem),"same text",sum(p["answer_1"]["text"]==p["answer_2"]["text"] for v in pk.values() for p in v))
