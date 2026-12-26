"""Run scripts.memory_eval of the code in the current folder, and keep what recall saw.

python trace_eval.py OUT.json REPEAT SET [SET ...]    The code is not changed, only watched.
The answers without memory are skipped: this run measures the memory only.
"""
import asyncio, json, sys
from pathlib import Path
sys.path.insert(0, ".")
from scripts import memory_eval as ev
from serene_reads.memory import recall

trace = []
original = recall.recall

async def watched(conn, reader, book, limit, query):
    found = await original(conn, reader, book, limit, query)
    rows = await (await conn.execute(
        "select m.id::text, m.kind, m.text, m.status, m.embedding::text as vector, m.updated_at::text,"
        " (select jsonb_agg(jsonb_build_object('type', e.event_type, 'seq', p.seq, 'words',"
        "   coalesce(e.payload->>'question', e.payload->>'text', e.payload->>'note', e.payload->>'value'),"
        "   'about', coalesce(e.payload->>'selection', e.payload->>'quote')))"
        "   from reader_events e left join passages p on p.id = e.passage_id"
        "   where e.event_id = any(m.event_ids)) as events"
        " from memories m where m.reader_id = %s order by m.updated_at desc", (reader,))).fetchall()
    trace.append({"reader": str(reader), "english": query.english, "vector": query.vector, "limit": limit,
                  "memories": rows, "chosen": [str(m.id) for m in found]})
    return found

recall.recall = watched
ask = ev.Scripted.follow_up
async def follow_up(self, sarvam):
    if sarvam is self.world.sarvam_off:
        return {"status": "skipped", "answer": "", "notes": [], "used": [], "shown": [], "attempts": 0}
    before = len(trace)
    answer = await ask(self, sarvam)
    for t in trace[before:]:
        if t["reader"] == str(self.reader): t["scenario"] = self.scenario["id"]
    return answer
ev.Scripted.follow_up = follow_up

out, repeat, sets = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3:]
factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
for name in sets:
    trace.clear()
    recall.recall = watched
    path = out.with_name(f"{out.stem}-{name}.json")
    asyncio.run(ev.main(name, path, repeat), loop_factory=factory)
    path.with_suffix(".trace.json").write_text(json.dumps(trace, ensure_ascii=False), encoding="utf-8")
