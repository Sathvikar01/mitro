# Evaluation cases

All readers in these files are invented. Nobody read these books in this way.

| Folder | Content | Use |
| --- | --- | --- |
| `memory/dev.json`, `interference.json`, `relevance.json` | Memory cases of the developer | Tune with them freely |
| `memory/scenarios.json`, `annotations.json`, `independent.json` | 30 and 32 frozen memory scenarios | Final runs only |
| `companion/dev.json`, `questions.json` | Briefings, Kannada questions, spoilers, links; and 30 questions about one page | Tune with them freely |
| `companion/situations.json` | The 20 proposals of phase 6.4 with the answers of two AI reviewers. The four `fresh` books are now used | A replay of the code, no paid call |
| `checks/*_dev.json` | Cases for the checks of what a model wrote, by the developer | Tune with them freely |
| `checks/*_heldout.json` | Written by the developer before the prompt | After the last change |
| `checks/*_sealed.json` | The same by an author who did not see the prompts or the code | Once, after the last change |
| `final/final.json` | 10 briefings (at least 30 claims), 20 Kannada questions, 15 spoiler attempts, 6 places in two books | **Once, after the version is chosen** |

`FROZEN.sha256` holds the hash of the frozen files. `companion_eval` refuses a changed final file.

An AI agent that did not see the code or the prompts wrote the final cases before the last tuning. The
text of each case names the place where the reader stopped, facts that are true there, and
statements that must not appear. A fresh AI judge reads each output beside the book. **An AI judge is
not a person.** The results and their limits are in the
[evaluation report](../../docs/evaluation-report.md).

## Before a new way to search

`tests/test_evidence.py` uses none of these files. Each case names its required, optional and
forbidden sources before it runs. It fails when a forbidden source reaches the search, a prompt or
the reader, also when the answer looks clean, and it names the first stage. The usual tests include
it. To compare two versions, see `scripts/evidence_report.py`.
