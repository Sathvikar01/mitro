# Cases of phase 6.1.1

Run: `python -m scripts.memory_lab CASES NOTES OUT [repeat]`. Format: [SPEC.md](SPEC.md), then [RUBRIC.md](RUBRIC.md) for
annotators and [STYLE.md](STYLE.md) for authors.

| File | Use |
| --- | --- |
| `dev.json`, `dev.notes.json` | 24 readers, 144 questions: English, Kannada, Hindi and mixed writing, 36 each. For tuning |
| `dev.notes-1.json`, `dev.notes-2.json` | The two separate annotations. They agree on 137 of 144 verdicts |
| `SEALED.sha256`, `CASES.sha256` | Hashes of the sealed set (30 readers, 180 questions), saved before the first change of the code |

Two AI agents wrote each set, and two others labelled it alone. For the sealed set they agree on 169 of 180 verdicts and 340 of 342
facts. A verdict counts only when both agree, else it is "may". The developer sees only these counts until the final
measurement. No person has checked the cases. The sealed set of phase 6.1 is a historical benchmark only.
