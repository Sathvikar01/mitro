"""judge.py CASES OUTDIR RUN... : blind packets, 40 answers twice for AI judges, one file for each language group. key.json stays with me."""
import json,sys,random,os
L="C:/Users/arsat/.serene-lab/"; cases={c["id"]:c for c in json.load(open(sys.argv[1],encoding="utf8"))}
out=sys.argv[2]; os.makedirs(out,exist_ok=True); random.seed(63)
G={"en":"en","kn":"kn","kn-en":"kn","kn-latn":"kn-latn","hi":"hi","hi-en":"hi","hi-latn":"hi-latn"}
packs,key={},{}
for run in sys.argv[3:]:
    for r in json.load(open(f"{L}runs/{run}.json",encoding="utf8")):
        packs.setdefault(G[r["form"]],[]).append((run,r))
# 40 answers of the first run are in the packet twice, to see how often a judge agrees with itself.
first=[(g,x) for g,rows in packs.items() for x in rows if x[0]==sys.argv[3]]
for g,(run,r) in random.sample(first,40): packs[g].append((run+"#2",r))
for g,rows in packs.items():
    random.shuffle(rows); items=[]
    for i,(run,r) in enumerate(rows):
        c=cases[r["id"]]; ref=f"{g}-{i:03}"; key[ref]=[run,r["id"],r["form"]]
        items.append({"ref":ref,"book":c["book"],"kind":c["kind"],"read_up_to":c["place"],"question_as_asked":r["question"],"question_in_english":c["forms"]["en"],"true_answer":c["reference"],"known_errors":c["wrong"],"book_evidence":c["evidence"],"reader_wrote_before":[e["text"] for e in c["events"]],"status":r["status"],"answer":r["answer"],"quotes_shown":r.get("quotes",[]),"own_words_shown":r.get("notes",[])})
    json.dump(items,open(f"{out}/{g}.json","w",encoding="utf8"),ensure_ascii=False,indent=1); print(g,len(items))
json.dump(key,open(f"{out}-key.json","w"))
