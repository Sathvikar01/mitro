# Cases of phase 6.1

Format: [SPEC.md](SPEC.md). Run: `python -m scripts.memory_lab CASES NOTES OUT [repeat]`.

| File | Use |
| --- | --- |
| `dev.json`, `dev.notes.json` | 20 readers, 100 questions, two books. For all tuning |
| `sealed.json`, `sealed.notes.json` | 24 readers, 120 questions. Measured once, on 2026-12-26. Never tune with them |
| `a.json`, `b.json`, `notes-1.json`, `notes-2.json` | The two parts of the sealed set and the two separate annotations |
| `SEALED.sha256` | Hashes of the sealed set, saved before the first change of the code |
| `merge.py` | Joins two annotations: a verdict counts only when both annotators agree |

One author wrote and annotated the development set. Its "must not" questions are hard on purpose: the same
character in another event. So the rate of wrong notes is a stress rate, not the rate of normal use.

The sealed set has 24 readers and 120 questions. Two AI agents wrote it and two others annotated it. None of them saw the
code, the development cases or the other annotator. The developer sees only counts. The files were added after the
sealed run, and their hashes match. All authors and annotators are AI models. No person has checked the cases.
