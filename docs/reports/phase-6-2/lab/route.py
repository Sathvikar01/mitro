"""Router on saved questions, no model call. Old rules = 120db13, new = the working copy."""
import json,subprocess,types,sys,collections
sys.path.insert(0,'C:/Users/arsat/.serene-lab/wt62/backend')
from mitro.memory import intent as new
old=types.ModuleType('old_intent'); sys.modules['old_intent']=old; exec(compile(open('C:/Users/arsat/.serene-lab/ml/intent_before.py',encoding='utf-8').read(),'old','exec'),old.__dict__)
L='C:/Users/arsat/.serene-lab/runs/'
sets={'ml-c1':json.load(open(L+'ml-c1.json',encoding='utf-8')),'ml-base':json.load(open(L+'ml-base.json',encoding='utf-8')),'ml-c2kn':json.load(open(L+'ml-c2kn.json',encoding='utf-8'))}
for n,rows in sets.items():
    for name,m in(('old',old),('new',new)):
        c=collections.Counter()
        for r in rows:
            en=r.get('english') or r['question']; a=m.asks_for([en],r['question']); own=r['kind']=='own'
            c['own caught' if own and a!='book' else 'own MISSED' if own else 'book ok' if a=='book' else 'book -> extra check']+=1
            if own and a!='mine' or not own and a!='book': print('  ',name,n,r['id'],r['form'],r['kind'],a,'|',r['question'],'|',en)
        print(n,name,dict(c))
