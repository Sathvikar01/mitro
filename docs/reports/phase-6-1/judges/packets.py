"""Blind packets for the judges: answers with and without memory in random order, and memories with their evidence."""
import json,random
from pathlib import Path
B=Path("LAB"); O=B/"judge"; O.mkdir(exist_ok=True)
rnd=random.Random(61); d=json.loads((B/"runs/sealed-G.json").read_text(encoding="utf-8"))["results"]
key={}; pk={"alice":[],"home":[]}; mem=[]
for r in d:
    for a in r["asks"]:
        x=a["with_memory"][0]; y=a["without_memory"]; y=y[0] if isinstance(y,list) else y
        order=[("with",x),("without",y)]; rnd.shuffle(order); i=f"{r['id']}{a['id']}"; key[i]=[n for n,_ in order]
        pk[r["book"]].append({"id":i,"read_up_to_passage":r["limit"],"question":a["question"],"selection":a.get("selection"),"language":a["language"],**{f"answer_{n+1}":{"status":v["status"],"text":v.get("answer"),"quotes":v.get("quotes")} for n,(_,v) in enumerate(order)}})
    for m in r["memories"]:
        if m["status"]=="active": mem.append({"id":f"{r['id']}-{m['id'][:8]}","kind":m["kind"],"memory":m["text"],"reader_words":{k:r["words"].get(k) or r["words"].get(k+" (corrected later)") for k in m["evidence"]}})
for b,v in pk.items(): (O/f"answers-{b}.json").write_text(json.dumps(v,ensure_ascii=False,indent=1),encoding="utf-8")
(O/"memories.json").write_text(json.dumps(mem,ensure_ascii=False,indent=1),encoding="utf-8"); (B/"judge-key.json").write_text(json.dumps(key),encoding="utf-8")
print({b:len(v) for b,v in pk.items()},len(mem),"same text",sum(p["answer_1"]["text"]==p["answer_2"]["text"] for v in pk.values() for p in v))
