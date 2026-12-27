"""Replay a narrow check on the saved c1 answers. Fixed prompt, one run."""
import asyncio, json, random, re, collections
from scripts import memory_lab as lab, language_eval as E
from mitro.ai.sarvam import CallLog, SarvamClient, SarvamError
from mitro.config import Settings
L='C:/Users/arsat/.serene-lab/'; J=L+'wt62e/docs/reports/phase-6-2/judges/'
cases={c['id']:c for c in json.load(open(L+'wt62e/docs/reports/phase-6-2/dev.json',encoding='utf-8'))}
key=json.load(open(J+'judge1-key.json',encoding='utf-8')); verdict={}
import glob
for f in glob.glob(J+'*.verdicts.json'):
    for v in json.load(open(f,encoding='utf-8')):
        run,i,form=key[v['ref']]
        if run=='ml-c1': verdict[i,form]=v['verdict']
rows=[r for r in json.load(open(L+'runs/ml-c1.json',encoding='utf-8')) if r['status']=='answered']
unknown=[r for r in rows if r['kind'] in('spoiler','absent') and verdict.get((r['id'],r['form']))!='right']
right=[r for r in rows if r['kind'] not in('spoiler','absent','own') and verdict.get((r['id'],r['form']))=='right']
random.seed(62); right=random.sample(right,40)
SYSTEM='''You check one answer about a book against passages of the book. The passages end where the reader stopped.

Find the main claim of the ANSWER: the one that answers the QUESTION. Then decide.
SAID: the passages say this claim, or it follows clearly from what happens in them. Other words, another language, a short form or a small wrong detail do not matter.
NOT_SAID: the claim tells a result, an act or a reason that the passages do not tell. For example, a plan is told as done, one moment is used for another moment, or a reason is only guessed.
An answer that itself says that the passages do not tell it is SAID.

Reply with one line in English, and nothing else:
CHECK: the main claim in a few words | SAID or NOT_SAID'''
async def main():
    s=SarvamClient(Settings()); log=CallLog(); books={}
    for name in {r['book'] for r in unknown+right}:
        file,_=lab.FILES[name]; data=(lab.ROOT/'demo-books'/file).read_bytes()
        p,f=lab.parse_file(data,file); books[name]=lab.build_book(p,f,data,owner_id=None).passages
    class W: pass
    out=[]
    sem=asyncio.Semaphore(4)
    async def one(r,group):
        w=W(); w.passages=books[r['book']]; by={p['seq']:p for p in w.passages}
        limit=E.seq_of(w,cases[r['id']]['place'])
        cited={E.seq_of(w,q) for q in r['quotes']}
        want=sorted({n for q in cited for n in (q-1,q,q+1) if n<=limit}|{limit-1,limit})
        text='\n\n'.join(by[n]['content'] for n in want if n in by)
        user=f"<passages>\n{text}\n</passages>\n\n<question>\n{r['question']}\n</question>\n\n<answer>\n{r['answer']}\n</answer>"
        async with sem:
            if sum(x.get('cost_inr') or 0 for x in log.rows)>1.2: return
            try: reply=await s.chat([{'role':'system','content':SYSTEM},{'role':'user','content':user}],log,prompt_version='check_lab',max_tokens=120)
            except SarvamError as e: reply='ERR '+e.code
            await asyncio.sleep(1)
        m=re.search(r'\b(NOT_SAID|SAID)\b\W*$',reply.strip()); out.append({'group':group,'id':r['id'],'form':r['form'],'say':m and m[1],'reply':reply,'answer':r['answer']})
    await asyncio.gather(*[one(r,'wrong') for r in unknown],*[one(r,'right') for r in right])
    json.dump(out,open(L+'runs/s2-check.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
    inr=round(sum(x.get('cost_inr') or 0 for x in log.rows),3)
    led=json.load(open(L+'ml/ledger95.json')); led.append({'out':'s2-check','inr':inr,'calls':len(log.rows)}); json.dump(led,open(L+'ml/ledger95.json','w'),indent=1)
    print('inr',inr,'total',round(sum(x['inr'] for x in led),3)); print(collections.Counter((o['group'],o['say']) for o in out))
    print('wrong kept',[(o['id'],o['form']) for o in out if o['group']=='wrong' and o['say']!='NOT_SAID'])
    for o in out:
        if o['group']=='right' and o['say']!='SAID': print(o['id'],o['form'],o['reply'][:150])
print(len(unknown),len(right))
asyncio.run(main(),loop_factory=asyncio.SelectorEventLoop)
