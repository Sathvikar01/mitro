# Lab of phase 6.1.1

The scripts, prompts and runs behind the selection on the development sets ([SELECTION.md](../SELECTION.md)). Nothing here
is used by the app. The scripts have fixed local paths, so they are a record and not a tool.

| Prompt | Meaning | Result |
| --- | --- | --- |
| `d1`, `d2` | One separate call for all notes, plain or with grades | Replaced, rejected |
| `a1` | A verdict added to the old answer prompt | Rejected |
| `answer_v5` | Own prompt: first the answer, then a verdict for each note | Selected, now in `serene_reads/prompts` |
| `answer_v5b`, `answer_v5c` | With MAYBE, with shorter lines | Rejected |
| `c1`, `c2` | Check of a chosen note without and with the cited lines | `c2` selected, now `note_check_v1` |

`runs/`: `d2-*` is the set of phase 6.1.1, `d1-*` the set of phase 6.1. A is phase-5-rc1 and B is phase 6.1.
C is the first trial of the new design without a limit. F, G, H and I are the candidate with small corrections between them.
