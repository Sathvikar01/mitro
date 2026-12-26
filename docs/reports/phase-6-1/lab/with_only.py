"""Run scripts.memory_eval of the current folder: only the answers with memory, at a slower pace.

python with_only.py SET OUT.json REPEAT    The code is not changed.
"""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, ".")
from scripts import memory_eval as ev

ev.PACE = 2.8  # Up to three chat calls for each question, and the provider allows about 60 a minute.
ask = ev.Scripted.follow_up
async def follow_up(self, sarvam):
    if sarvam is self.world.sarvam_off:
        return {"status": "skipped", "answer": "", "notes": [], "used": [], "shown": [], "attempts": 0}
    return await ask(self, sarvam)
ev.Scripted.follow_up = follow_up
asyncio.run(ev.main(sys.argv[1], Path(sys.argv[2]), int(sys.argv[3])), loop_factory=asyncio.SelectorEventLoop)
