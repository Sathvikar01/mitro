"""Recognition of the synthetic development audio: plain, with names of the read pages as keyterms, and in code-mix mode."""
import json,sys,time,httpx,re,statistics as st
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,"C:/Users/arsat/.serene-lab/wt62/backend")
from mitro.ingestion import build_book,parse_file
from mitro.ai.retrieval import _NAME
from scripts.memory_lab import FILES,ROOT
L="C:/Users/arsat/.serene-lab/ml/"
K=next(l.split("=",1)[1].strip().strip('"') for l in open("C:/Users/arsat/.t3/projects/serene-reads/.env",encoding="utf8") if l.startswith("SARVAM_API_KEY="))
P={}
for n in("alice","home"):
    f=ROOT/"demo-books"/FILES[n][0]; d=f.read_bytes(); a,b=parse_file(d,f.name); P[n]=build_book(a,b,d,owner_id=None).passages
def names(c):
    out=[]; w=" ".join(c["place"].split())
    for p in P[c["book"]]:
        out.append(p["content"])
        if w in " ".join(p["content"].split()): break
    t="\n".join(out); low=set(re.findall(r"\b[a-z’'-]+",t))
    return [n for n,k in Counter(_NAME.findall(t)).most_common() if k>=3 or n.lower() not in low][:50]
def cer(a,b):
    f=lambda s:re.sub(r"[^\w]|_","",s.lower()); a,b=f(a),f(b); p=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        c=[i]
        for j,y in enumerate(b,1): c.append(min(p[j]+1,c[-1]+1,p[j-1]+(x!=y)))
        p=c
    return p[-1]/max(1,len(a))
cases=json.load(open(L+"dev/dev.json",encoding="utf8")); c=httpx.Client(headers={"api-subscription-key":K},timeout=60); out=[]
def one(j):
    case,f,v=j; wav=open(f"{L}dev/audio/{case['id']}-{f}.wav","rb").read()
    d={"model":"saaras:v4","mode":"codemix" if v=="codemix" else "transcribe"}
    if v=="names": d["keyterms"]=json.dumps(names(case))
    for go in range(4):
        s=time.perf_counter(); r=c.post("https://api.sarvam.ai/speech-to-text",files={"file":("a.wav",wav,"audio/wav")},data=d); t=time.perf_counter()-s
        if r.status_code==200: break
        if r.status_code!=429: print(r.status_code,r.text[:300]); break
        time.sleep(4)
    b=r.json() if r.status_code==200 else {}
    return {"id":case["id"],"form":f,"v":v,"said":case["forms"][f],"heard":b.get("transcript",""),"lang":b.get("language_code"),"s":t}
jobs=[(k,f,v) for k in cases for f in("en","kn","hi","kn-en","hi-en") for v in sys.argv[1:]]
with ThreadPoolExecutor(3) as x: out=list(x.map(one,jobs))
json.dump(out,open("C:/Users/arsat/.serene-lab/runs/stt2.json","w",encoding="utf8"),ensure_ascii=False,indent=1)
for v in sys.argv[1:]:
    for f in("en","kn","hi","kn-en","hi-en"):
        m=[r for r in out if r["form"]==f and r["v"]==v]
        print(v,f,"cer",round(st.mean(cer(r["said"],r["heard"]) for r in m),3),"p50",round(st.median(r["s"] for r in m),2),"lang ok",sum((r["lang"] or "")[:2]==f[:2] for r in m),"/",len(m))
