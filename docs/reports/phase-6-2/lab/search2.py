"""Search variants on the cached queries: which find the evidence?"""
import asyncio,json,os,sys,uuid,collections
import psycopg
from scripts import memory_lab as lab
from serene_reads.ai import retrieval as R
from serene_reads.ai.sarvam import CallLog
from serene_reads.config import Settings
L='C:/Users/arsat/.serene-lab/ml/'
cases=json.load(open(sys.argv[1],encoding='utf8')); Q=json.load(open(L+sys.argv[2],encoding='utf8')); base={(r['id'],r['form']):r['english'] for r in json.load(open(L+'../runs/ml-base.json',encoding='utf8'))}
cases=[c for c in cases if c['evidence']]
V=L+'vec.json'; vec=json.load(open(V)) if os.path.exists(V) else {}
def eng(c,f,m):
    q=c['forms'][f]
    if f=='en' or m=='raw': return q
    if m=='base': return base[c['id'],f] or q
    return Q.get(f"{c['id']}|{f}|{m}") or q
def seq(w,t): t=' '.join(t.split()); return next(p['seq'] for p in w.passages if t in ' '.join(p['content'].split()))
# name: (english for words, vectors)
W=('names',['names','raw'])
VAR={f'top{t} win{w} ctx{c} k{k}':(*W,t,w,c,k) for t,w,c,k in ((7,2,9000,20),(10,2,9000,20),(10,1,9000,20),(14,1,9000,20),(7,2,14000,20),(10,2,14000,20),(14,1,14000,20),(14,2,14000,20),(10,2,20000,20),(14,2,20000,20),(20,2,24000,20),(10,2,14000,5),(10,2,14000,60))}
async def main():
    s=lab.SarvamClient(Settings()) if hasattr(lab,'SarvamClient') else None
    need={eng(c,f,m) for c in cases for f in c['forms'] for m in('raw','base','mayura','llm','names')}-set(vec); need=sorted(need)
    for i in range(0,len(need),32):
        g=need[i:i+32]; v=await s.embed([f'task: search result | query: {t}' for t in g],CallLog()); vec.update({t:[round(x,6) for x in y] for t,y in zip(g,v)}); await asyncio.sleep(1.2)
    json.dump(vec,open(V,'w')); res=collections.defaultdict(lambda:collections.Counter()); miss=collections.defaultdict(list)
    for name in('alice','home'):
        db=f'lab_{uuid.uuid4().hex[:10]}'; srv=os.environ['TEST_DATABASE_URL']
        with psycopg.connect(srv,autocommit=True) as c: c.execute(f'create database "{db}"')
        w=lab.LabWorld(psycopg.conninfo.make_conninfo(srv,dbname=db),Settings(),name)
        try:
            await w.open()
            who=w.new_reader(1)
            for c in (c for c in cases if c['book']==name):
                lim=seq(w,c['place']); ev=[seq(w,e) for e in c['evidence']]
                for f in c['forms']:
                    async with w.db.reader_tx(who) as conn:
                        for v,(words,vs,TOP,WIN,CTX,KK) in VAR.items():
                            R.MAX_CONTEXT_CHARS=CTX
                            par={'book':w.book,'limit':lim,'query':eng(c,f,words)}; ranks=[await (await conn.execute(R._LEXICAL,par)).fetchall()]
                            for t in dict.fromkeys(eng(c,f,m) for m in vs):
                                par['vector']='['+','.join(f'{x:.6f}' for x in vec[t])+']'; ranks.append(await (await conn.execute(R._SEMANTIC,par)).fetchall())
                            sc=collections.defaultdict(float)
                            for r in ranks:
                                for k,row in enumerate(r): sc[row['seq']]+=1/(KK+k)
                            best=sorted(sc,key=lambda q:-sc[q])[:TOP]; steps=[a*b for a in range(1,WIN+1) for b in(-1,1)]
                            got={p.seq for p in await R.load(conn,w.book,best+[q+d for d in steps for q in best],limit_seq=lim)}
                            ok=all(e in got for e in ev); res[v][f]+=ok
                            if not ok: miss[v].append(c['id']+'|'+f)
        finally:
            await w.close()
            with psycopg.connect(srv,autocommit=True) as c: c.execute(f'drop database "{db}" with (force)')
    F=list(cases[0]['forms']); print(f"{'of '+str(len(cases)):28}",*[f'{f:>8}' for f in F],'   all')
    for v in VAR: print(f'{v:28}',*[f'{res[v][f]:8}' for f in F],f'{sum(res[v].values()):6}')
    json.dump(miss,open(L+'miss.json','w'))
asyncio.run(main(),loop_factory=asyncio.SelectorEventLoop)
