"""language_eval with a hard limit of cost. Usage: guarded.py LIMIT_INR cases out [options]"""
import json, sys, pathlib, importlib
import asyncio, time, httpx
PROBE = httpx.AsyncClient(timeout=5); FAULTS = []
post = httpx.AsyncClient.post
async def noted(self, url, **more):
    try: return await post(self, url, **more)
    except httpx.HTTPError as error: FAULTS.append(f"{time.strftime('%X')} {url} {error!r} {error.__context__!r}"); raise
httpx.AsyncClient.post = noted
limit = float(sys.argv.pop(1))
from scripts import language_eval as E
from mitro.ai.sarvam import CallLog
LEDGER = pathlib.Path('C:/Users/arsat/.serene-lab/ml/ledger95.json')
spent = {'inr': 0.0}
adds = []
old_add = CallLog.add
def add(self, **row):
    r = old_add(self, **row); adds.append(r); return r
CallLog.add = add
def cost(): return sum(r.get('cost_inr') or 0 for r in adds)
one = E.one
import os
ONLY = json.load(open(os.environ['ONLY'])) if os.environ.get('ONLY') else None  # [[id, form]] after a network fault
async def guarded(world, case, form, audio):
    refused = any('402' in str(r.get('error_code')) or 'quota' in str(r.get('error_code')) for r in adds)
    if cost() > limit or refused or (ONLY and [case['id'], form] not in ONLY):
        return {k: case[k] for k in ('id','book','kind','reference','wrong')} | {'form': form, 'question': case['forms'][form], 'status': 'not_run', 'answer': '', 'found': 0, 'of': 0, 'seconds': 0}
    for _ in range(24):  # Do not start a question while the connection is down.
        try: await PROBE.get('https://api.sarvam.ai/'); break
        except httpx.HTTPError as error: FAULTS.append(f"{time.strftime('%X')} probe {error!r} {error.__context__!r}"); await asyncio.sleep(5)
    else: raise SystemExit('no connection for two minutes')
    return await one(world, case, form, audio)
E.one = guarded
from mitro.db import Database  # On a busy computer the local database answers late.
start = Database.__init__
def patient(self, *a, **k): start(self, *a, **k); self.pool.timeout = 90
Database.__init__ = patient
from mitro.ai.sarvam import SarvamClient
RAW = []; chat = SarvamClient.chat
async def kept(self, messages, log, **more):
    reply = await chat(self, messages, log, **more)
    RAW.append({'prompt': more.get('prompt_version'), 'user': messages[1]['content'][-3500:], 'reply': reply}); return reply
SarvamClient.chat = kept
try: E.main()
finally:
    pathlib.Path(sys.argv[2]).with_suffix('.raw.json').write_text(json.dumps(RAW, ensure_ascii=False, indent=1), 'utf-8')
    old = json.loads(LEDGER.read_text()) if LEDGER.exists() else []
    old.append({'out': sys.argv[2], 'inr': round(cost(), 3), 'calls': len(adds)})
    LEDGER.write_text(json.dumps(old, indent=1))
    print('faults', len(FAULTS), *FAULTS[:6], *FAULTS[-3:], sep='\n')
    print('spent now', round(cost(), 3), 'total', round(sum(x['inr'] for x in old), 3))
