# Phase 6.2, checkpoint: not finished

Written on 2026-12-27. **Phase 6.2 is partial. It is not merged and not deployed.** The work stopped on 2026-12-26 at about
18:14 UTC, because the Sarvam account had no credits left (HTTP 402). All questions and readers are synthetic. AI models judged
the answers. **No person, and no native speaker, checked a question or an answer.**

## Answers, development set (36 questions in 7 forms, 252 answers per run)

Blind AI judges compared `ml-base` (before phase 6.2) with `ml-c1` (questions rewritten in English with the names of the read pages).
"Right" counts only completely right answers.

| Form | Before | Candidate c1 |
| --- | --- | --- |
| English | 26/36 | 31/36 |
| Kannada | 21/36 | 27/36 |
| Hindi | 25/36 | 26/36 |
| Kannada with English words | 26/36 | **23/36, worse** |
| Hindi with English words | 23/36 | 26/36 |
| Kannada in Latin letters | 18/36 | 22/36 |
| Hindi in Latin letters | 21/36 | 24/36 |
| **All** | **160/252, 63%** | **179/252, 71%** |

| Other measure | Before | Candidate c1 | Target |
| --- | --- | --- | --- |
| Partly right / wrong | 36 / 56 | 33 / 40 | |
| Answers with a false statement | 41 | 40 | |
| Spoiler leaks | 2 | 0 | 0 |
| Unsupported claims about the reader | 0 | **1** | 0 |
| Model calls per question, not English | 0.94 to 1.22 | **2.06 to 2.56** | 1.5 or less |

Each set ran once, so small differences can be chance. The 95% target is **not met**. The search now finds the passage for most
questions (Kannada: 27 of 27, before 20 of 27). So most errors that are left come from the answer step.

## Speech

| Measure | Result |
| --- | --- |
| Recognition, recordings of people (FLEURS, general sentences, not book questions) | Word errors: English 5.6% (30 clips), Hindi 8.0% (28), Kannada 13.5% (23) |
| Language hint for recognition | No difference on these clips |
| Names of the read pages as a hint (`stt2.json`, synthetic voices) | **No conclusion.** 101 of 360 calls have no text, because the credits ended |
| Speech, first sound, 5 texts per language | 0.21 to 0.30 s as a stream, 1.88 to 2.19 s for the complete file |

## State of each experiment

| Experiment | State |
| --- | --- |
| Baseline | Complete |
| c1: English query with names from the read pages | Complete and judged. In `feature/6-2-language` |
| c2: Kannada only | Ran, 36 answers, not judged |
| c3 | Failed at the start: no database connection on a loaded computer. No data |
| Commit `aa7f202`: ignore a draft before the status | Unit tests only. No model run |
| `lab/prompts/answer_v6-draft.md` | **Never run.** A draft for the errors of the answer step |
| Streamed speech | In `feature/6-2-voice`. Unit tests only, no complete browser walk |
| Direct reasoning without translation, as a full comparison | Not done |
| Voice questions from recording to answer | Not done |
| Sealed set | **Not used.** SHA-256 `cf373b90f34227c0786fd165b24ebe3e96e06caaa9ef4aa2a17892a9b79547a4` |

## To finish, when there are credits

1. Run the development set on the current language branch, then with `answer_v6`. Judge both blind.
2. Reduce the calls per question, and find the cause of the worse mixed Kannada result.
3. Repeat the recognition test with names. Test voice questions from recording to answer.
4. Run the sealed set once on the final commit. Then run the browser walk and the independent review.

## Files

`dev.json` is the development set. `runs/` has the raw results, `judges/` the blind packets, verdicts and key, `lab/` the scripts with
fixed local paths. Not in the repository: the sealed set, the synthetic audio (28 MB) and the vectors (5 MB). The reference texts in
`stt-human.json` come from FLEURS (Google, CC BY 4.0).
