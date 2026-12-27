"""English versions of each question, by method. Cached in ml/queries.json."""
import asyncio,json,re,sys,time,collections
from pathlib import Path
from serene_reads.ai.sarvam import CallLog, SarvamClient, SarvamError
from serene_reads.config import Settings
L=Path('C:/Users/arsat/.serene-lab/ml'); K='C:/Users/arsat/.serene-lab/kit/'; N={'alice':6,'home':4}
T={b:' '.join(' '.join(open(f'{K}{b}-{i}.txt',encoding='utf8').read().split()) for i in range(1,n+1)) for b,n in N.items()}
def names(book,place,most=40):
    t=T[book]; t=t[:t.index(' '.join(place.split()))+len(place)]
    mid=collections.Counter(re.findall(r"(?<=[a-z,;] )(?:[A-Z][a-z’'-]+)(?: [A-Z][a-z’'-]+)*",t)); low=set(re.findall(r"\b[a-z]+\b",t))
    return [n for n,c in mid.most_common() if n.lower() not in low or c>=3][:most]
async def main():
    s=SarvamClient(Settings()); cases=json.load(open(sys.argv[1],encoding='utf8')); methods=sys.argv[2].split(','); out=L/sys.argv[3]
    done=json.load(open(out,encoding='utf8')) if out.exists() else {}; prompt=(L/'query_v1.md').read_text('utf8'); at=0.0; secs=collections.defaultdict(list); inr=collections.Counter()
    async def one(c,f,m,i):
        q=c['forms'][f]; key=f"{c['id']}|{f}|{m}"
        if key in done: return
        await asyncio.sleep(i*(1.05 if m!='mayura' else .35)); log=CallLog(); t=time.perf_counter()
        try:
            if m=='mayura':
                d,_=await s._post('translate','mayura:v1','/translate',log,json={'model':'mayura:v1','input':q,'source_language_code':f[:2]+'-IN','target_language_code':'en-IN'}); r=d['translated_text']
            else:
                body=(f"<names>{', '.join(names(c['book'],c['place']))}</names>\n" if m=='names' else '')+f'<question>\n{q}\n</question>'
                r=await s.chat([{'role':'system','content':prompt},{'role':'user','content':body}],log,prompt_version='query_v1',max_tokens=200)
        except SarvamError as e: print(key,e.code); return
        secs[m].append(time.perf_counter()-t); inr[m]+=sum(x.get('cost_inr') or 0 for x in log.rows); done[key]=r.strip().splitlines()[0] if r.strip() else ''
    for_=[(c,f) for c in cases for f in c['forms'] if f!='en']
    chat=[(c,f,m) for m in methods if m!='mayura' for c,f in for_]; may=[(c,f,'mayura') for c,f in for_] if 'mayura' in methods else []
    await asyncio.gather(*(one(*x,i) for g in (chat,may) for i,x in enumerate(g)))
    json.dump(done,open(out,'w',encoding='utf8'),ensure_ascii=False,indent=0)
    for m in secs: v=sorted(secs[m]); print(m,len(v),'p50 %.2f p95 %.2f'%(v[len(v)//2],v[int(.95*len(v))]),'INR each %.4f'%(inr[m]/len(v)))
asyncio.run(main())
