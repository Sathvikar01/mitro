import asyncio,json,re,sys,time,wave,unicodedata,statistics
from pathlib import Path
from serene_reads.ai.sarvam import CallLog, SarvamClient, SarvamError
from serene_reads.config import Settings
D=Path('C:/Users/arsat/.serene-lab/ml/fleurs')
def norm(t): return re.sub(r'\s+',' ',''.join(c for c in unicodedata.normalize('NFC',t.lower()) if unicodedata.category(c)[0] in 'LMN ' or c==' ')).strip()
def dist(a,b):
    d=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        p,d[0]=d[0],i
        for j,y in enumerate(b,1): p,d[j]=d[j],min(d[j]+1,d[j-1]+1,p+(x!=y))
    return d[-1]
async def main():
    s=SarvamClient(Settings()); clips=json.load(open(D/'clips.json',encoding='utf8')); out=[]
    async def one(c,hint,i):
        await asyncio.sleep(i*1.0); data=(D/'opus'/c['file'].replace('.wav','.ogg')).read_bytes()
        with wave.open(str(D/'wav'/c['file'])) as w: sec=w.getnframes()/w.getframerate()
        if sec>29: return
        t=time.perf_counter()
        try: r=await s.transcribe(data,'audio/ogg',sec,CallLog(),hint=hint)
        except SarvamError as e: out.append(dict(file=c['file'],lang=c['lang'],hint=bool(hint),error=e.code)); return
        a,b=norm(c['text']),norm(r.text)
        out.append(dict(file=c['file'],lang=c['lang'],hint=bool(hint),text=c['text'],heard=r.text,detected=r.language,audio=round(sec,1),seconds=round(time.perf_counter()-t,2),we=dist(a.split(),b.split()),w=len(a.split()),ce=dist(a.replace(' ',''),b.replace(' ','')),c=len(a.replace(' ',''))))
    jobs=[(c,h) for c in clips for h in (None,c['lang'])]
    await asyncio.gather(*(one(c,h,i) for i,(c,h) in enumerate(jobs)))
    json.dump(out,open(D.parent/'stt-human.json','w',encoding='utf8'),ensure_ascii=False,indent=1)
    for l in ('kn','hi','en'):
        for h in (False,True):
            r=[o for o in out if o['lang']==l and o['hint']==h]; g=[o for o in r if 'we' in o]
            print(l,'hint' if h else 'auto',len(g),'/',len(r),'WER %.1f%% CER %.1f%%'%(100*sum(o['we'] for o in g)/sum(o['w'] for o in g),100*sum(o['ce'] for o in g)/sum(o['c'] for o in g)),'wrong language',sum(o['detected'][:2]!=l for o in g),'p50',statistics.median(o['seconds'] for o in g),'p95',sorted(o['seconds'] for o in g)[int(.95*len(g))],'min',round(sum(o['audio'] for o in g)/60,1))
asyncio.run(main())
