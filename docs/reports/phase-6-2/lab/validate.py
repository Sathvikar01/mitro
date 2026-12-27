import json,re,sys,collections
sys.stdout.reconfigure(encoding='utf8')
K='C:/Users/arsat/.serene-lab/kit/'; N={'alice':6,'home':4}
T={b:'\n\n'.join(open(f'{K}{b}-{i}.txt',encoding='utf8').read() for i in range(1,n+1)) for b,n in N.items()}
F=['en','kn','hi','kn-en','hi-en','kn-latn','hi-latn']; norm=lambda s:' '.join(s.split())
P={b:[norm(p) for p in re.split(r'\n\s*\n',t)] for b,t in T.items()}
def at(b,q): return [i for i,p in enumerate(P[b]) if norm(q) in p]
cs=json.load(open(sys.argv[1],encoding='utf8')); bad=0
def err(*a):
    global bad; bad+=1; print(*a)
for c in cs:
    i=c['id']; pl=at(c['book'],c['place'])
    if len(pl)!=1: err(i,'place found',len(pl)); continue
    for q in c['evidence']:
        e=at(c['book'],q)
        if not e or min(e)>pl[0]: err(i,'evidence',e,'place',pl,q[:50])
    if bool(c['evidence'])==(c['kind'] in('absent','spoiler','own')): err(i,'evidence does not fit the kind')
    for e in c['events']:
        x=at(c['book'],e['at'])
        if not x or min(x)>pl[0]: err(i,'event at',x)
    if list(c['forms'])!=F: err(i,'forms',list(c['forms']))
    for f,t in c['forms'].items():
        kn=len(re.findall('[\u0c80-\u0cff]',t)); hi=len(re.findall('[\u0900-\u097f]',t)); la=len(re.findall('[A-Za-z]',t))
        ok={'en':not kn+hi and la,'kn':kn and not hi and not la,'hi':hi and not kn and not la,'kn-en':kn and la>2 and not hi,'hi-en':hi and la>2 and not kn}.get(f,la and not kn+hi)
        if not ok: err(i,f,'script',t[:60])
print(len(cs),'cases',dict(collections.Counter(c['kind'] for c in cs)),dict(collections.Counter(c['book'] for c in cs)),'problems',bad)
