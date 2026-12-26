# Rejected experiment: the answer model chooses among six notes

Do not merge this branch. It is kept as evidence.

**Hypothesis:** similarity limits hide useful notes. If the answer model gets the 6 closest notes, without a limit, it can
choose the right one in the same call.

**Change:** `recall.py` gives the 6 closest notes. `answer_v4.md` says that most of them do not fit.

**Result** (100 questions of `evals/memory/phase-6-1/dev.json`, 1 run):

| | Baseline | This branch |
| --- | --- | --- |
| Useful note shown | 21 of 47 | 36 of 47 |
| Wrong note on a question that needs none | 18 of 46 | 32 of 46 |

**Conclusion:** rejected. The model finds more notes, but it names a note almost always. In one long prompt, the choice of
a note does not get a real decision. A separate small call does (`pick_v1`).
