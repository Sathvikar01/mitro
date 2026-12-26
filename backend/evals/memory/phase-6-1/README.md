# Cases of phase 6.1

Format: [SPEC.md](SPEC.md). Run: `python -m scripts.memory_lab CASES NOTES OUT [repeat]`.

| File | Use |
| --- | --- |
| `dev.json`, `dev.notes.json` | 20 readers, 100 questions, two books. For all tuning |
| `SEALED.sha256` | Hashes of the sealed set, saved before the first change of the code |
| `merge.py` | Joins two annotations: a verdict counts only when both annotators agree |

The sealed set has 24 readers and 120 questions. Two AI agents wrote it and two others annotated it. None of them saw the
code, the development cases or the other annotator. The developer sees only counts. The files are added after the one
sealed run, and their hashes must match. All authors and annotators are AI models. No person has checked the cases.
