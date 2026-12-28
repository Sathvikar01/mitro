"""python subtitles.py <one|two> <out.srt>"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
film, out = sys.argv[1], sys.argv[2]
cues = json.loads((HERE.parent / "cues.json").read_text())[film]
words = json.loads((HERE / "script.json").read_text())[film]
took = json.loads((HERE / "durations.json").read_text())[film]
rows = [(cues[k], cues[k] + took[k], words[k]) for k in words]
if "answer" in cues:
    a = cues["answer"]
    rows += [(a, a + 3.9, "(Mitro, in Kannada) The rabbit took a watch out of its waistcoat pocket."), (a + 4.0, a + 7.8, "(Mitro, in Kannada) Alice looked at the watch, astonished.")]
rows.sort()


def clock(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


text = []
for i, (a, b, line) in enumerate(rows):
    after = rows[i + 1][0] if i + 1 < len(rows) else cues["length"]
    text.append(f"{i + 1}\n{clock(a)} --> {clock(min(b + 0.6, after - 0.04))}\n{line}\n")
Path(out).write_text("\n".join(text))
