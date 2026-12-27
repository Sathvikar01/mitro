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

## Where the errors come from

From the saved answers and verdicts, 252 per run. The groups were made by a rule and not by a person.

| Cause | Before | Candidate c1 |
| --- | --- | --- |
| The search did not find the passage | 31 | 6 |
| The passage was found, and the answer has a false statement | 25 | 23 |
| The passage was found, and the answer is incomplete | 9 | 12 |
| The passage was found, and the app refused | 7 | 3 |
| The book does not tell it yet, and the app said too much | 17 | 19 |
| **A question about the reader's own words got the wrong source or the wrong words** | **3** | **10** |

So c1 repaired the search, and it made questions about the reader's own words **worse: 18/21 right before, 11/21 with c1**. The one
unsupported claim about the reader is in this group. The new English questions had shapes that the router did not know.

**Repair, tested without a model.** On the 252 saved c1 questions, the router now finds 21 of 21 questions about own words (c1: 16) and
takes none of the 231 others. The rules were written for these questions, so this number is not a fair test. The 29 English questions of
the 6.1 closure set give the same result as before. The answers must still be measured. Not repaired: "before the goat scene" also shows
a later remark.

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
| After c1: ignore a draft before the status (`aa7f202`), router repair (`7b3b5d2`) | Unit tests and the router test above. No model run |
| `lab/prompts/answer_v6-draft.md` | **Never run.** A draft for the errors of the answer step |
| Streamed speech | In `feature/6-2-voice`. In Chromium with saved audio and a slow local server, the sound starts after 0.04 to 0.32 s, before all parts are there. Replay makes no new request, and a cut connection gives an error and a new try. Not tested with the live service in the browser |
| Direct reasoning without translation, as a full comparison | Not done |
| Voice questions from recording to answer | Not done |
| Sealed set | **Not used.** SHA-256 `cf373b90f34227c0786fd165b24ebe3e96e06caaa9ef4aa2a17892a9b79547a4` |

## Code review of the two feature branches

A second agent read the code and had no part in writing it. It is a model, not a person. It found nothing critical. The repairs have
tests, but no run with the live models: the scores in this report are from before them.

| Level | Finding | State |
| --- | --- | --- |
| High | The rewrite call hid a claim about the reader, for questions not in English | Repaired, `3021580` |
| High | A name that only the machine English contained counted as known to the reader | Repaired, `3021580` |
| Medium | The router took "What is it I should think" as a question about own words | Repaired, `3021580` |
| Medium | A slow or unusable rewrite was not recorded as such | Repaired, `3021580` |
| Medium | A speech service that hangs could hold the reader for more than 90 s | Repaired, `333d55b` |
| Low | "nidde" (sleep) matched as a word about the past; an old call in `retrieval_eval.py` | Repaired, `3021580` |
| Low | Old speech after a memory was deleted, and speech kept after sign-out | Repaired, `333d55b` |
| Low | A stream that breaks after its first part is recorded as `ok` | Open |

## Second look at the results by two models

Claude Opus 5.6 and GPT-6.3 Astra read the raw answers and verdicts independently, after the target was missed. Their numbers were
read from the files here. What they expect from a repair is only a judgement. Main points, with corrections to this report:

- **c1 changed two things.** Besides the English question, the search gives up to 20 passages and 24,000 characters (before: 7 and
  9,000). In a search simulation by Opus with the saved vectors, the larger context alone found 175 of 189, and with the rewrite 181.
  So this report gives the rewrite too much credit.
- **The largest group** is a question about something that the read pages do not tell yet: 19 of the 73 answers that are not right (m03, m16,
  m26, m31). The app reports a plan or a state as the result.
- **Own words, 10 answers:** 5 come from the router. In 2, the model refused the right note and the app said that nothing is kept. In 3,
  "before the goat" was ignored. The router repair can help only the first 5.
- **Mixed Kannada** lost 4 answers and gained 1. Two losses come from the router. This is too few to prove a separate problem.
- m09 and m23 contain wrong words on purpose, as speech recognition makes them. They cost 10 answers.
- The judges are not consistent on some equal errors, and no answer was judged twice. 36 questions cannot prove 95%.
- The number of calls before phase 6.2 leaves out the translation service and the calls for own words, so the two columns are not equal.
- Both models say that 95% is not realistic now. Opus expects 80 to 85% after the repairs.

| Repair | State |
| --- | --- |
| Show the reader's own words when the model refuses notes that share two words with the question | In `feature/6-2-language`, tests without a model |
| Hindi "what comment did I make" without the English question | In `feature/6-2-language`, tests without a model |
| Where the reader stopped, who acts, wrong words from speech, facts first (`answer_v6`, `answer_v7`) | In `experiment/6-2-answer-step`. `answer_v6` measured 2026-12-27, failed (below). `answer_v7`, for questions with memories, was never measured |
| Rewrite only when the first search gives no answer, to reach 1.5 calls | Not built. It needs a comparison with the model |
| "Before the goat" as a limit in time; 25 passages and 30,000 characters | Not built |

## Small paid tests, 2026-12-27

A new key with little credit. Each test had a hard cost limit. Total 7.32 INR by our own call log (`runs/cost-ledger.json`).

| Test | Result | Decision |
| --- | --- | --- |
| `answer_v6`, 6 "not told yet" and 3 own-words questions, 7 forms | Not told yet: about 25 of 42 right (before 23, needed 32). Own words: 20 of 21 shown, 16 of 21 strictly right (before 11) | Prompt failed. The own-words repair stays |
| `answer_v8`, a line of proof before the answer | Refused 21 of 28 as it should, but answered only 21 of 54 questions that have an answer. It lost 30 of 51 good answers | Failed, dropped |
| A second call that checks the answer | Stopped 3 of 19 wrong answers, and 0 of 40 right ones | Failed, dropped |

These counts are one reading by the developer, who knew the version. They are not blind. Of the 21 own-words answers, 4 on "before the
goat" also show a later remark, and one Kannada question in Latin letters failed on a bad rewrite.

Both models were asked again. Both said: stop work on the "not told yet" group, and run the whole set once on the version that could be
released.

## Gate for the full run, written before the run

Version: `feature/6-2-language` with `main` merged in, `4081b8a`, released prompts. All 252 answers, once. Blind judges get them mixed
with the old base run and with 40 answers twice. Where the two models gave different limits, the stricter one counts.

1. No spoiler and no false claim about the reader.
2. At least 179 of 252 right, and more than the base run in the same packet.
3. Own words: at least 19 of 21 right.
4. "Not told yet" (m03, m16, m26, m31): at least 9 of 28 right.
5. No answer on at most 12 of the 189 ordinary questions, and at most 3 more than `ml-c1` on questions with an answer.
6. Every mixed Kannada answer that got worse is read.

If a point fails, `main` stays as it is. The set was used during development, so the result is a development number, not proof of 95%.
"Before the goat" is a known limit: the test does not store the place of a remark, so a repair could not be measured here.

## Full run, 2026-12-27: the gate failed

252 answers from `4081b8a`, 10.96 INR. The connection of the test computer failed during 30 answers. The model gave no answer to
these, so only they were run again (`runs/ship-4081b8a-net.json` failed for the same reason, `-net2.json` worked). Seven kept answers
also had a connection fault or timeout in a step. `runs/ship-4081b8a-full.json` is the joined run. Output of the gate script: `runs/gate2.txt`.

| Point | Limit | Result | |
| --- | --- | --- | --- |
| Spoilers | 0 | 1 flag (m31, Kannada) | Failed |
| False claims about the reader | 0 | 0 | Passed |
| Right answers | 179 of 252 | 171 of 252 (68%) | Failed |
| More than the base run, same packet | 162 | 171 | Passed |
| Own words | 19 of 21 | 15 of 21 (base 18) | Failed |
| "Not told yet" | 9 of 28 | 5 of 28 (base 11) | Failed |
| No answer, ordinary questions | at most 12 of 189 | 10 (`ml-c1` 9, base 32) | Passed |
| Mixed Kannada answers worse than base | read each | 5 | Read |

The judges were AI models and not native speakers. They gave 40 of 40 repeated answers the same verdict, but both copies were in one
packet, so a judge could remember the first. The judge of `kn.json` saw parts of the Hindi packet by accident, without verdicts.

### What two models said about this result

Claude Opus 5.6 (extra high effort) and GPT-6.3 Astra (high effort) read the raw files again, separately. Both said: the failure is
valid, `main` stays, and no part of the language work is worth a release alone. The gate was not changed after the run.

- **A fault in the test.** `language_eval.py` records all remarks of a reader in one transaction, so they get the same time. The
  question m34, "before the goat", then depends on an accidental order, in the base run too. It gave 4 of the 6 lost own-words answers.
  If these 4 were right, the total would be 175 of 252, and the gate would still fail. Repair the test before the next run.
- **A real fault.** For m22, Kannada in Latin letters, the English rewrite changed "what did I say" into "Where did Bimala say she got
  the foreign clothes from?". The app then said that nothing was found. The base run has no rewrite and was right.
- **"Not told yet".** Probable cause: more pages in the prompt (20 passages, before 7). The model takes a nearby fact as the answer. The
  same change gives most of the gains. Not proved, because no run changed only this.
- **Spoilers.** The flag for m31 is correct. The base run has two flags: m31 Kannada, and m15 Kannada in Latin letters.
- **Disputed verdicts.** Both would call m22 Kannada and m13 English right. Opus disputes four more. With all its corrections the total
  is 173 of 252, and own words 16 of 21. The table above keeps the blind verdicts.
- **Size of the gain.** 40 answers became right and 31 were lost. Opus calculated p = 0.34, so this can be chance.

## Still open for Phase 6.2

0. The time of the remarks in the test, and the rewrite of own-words questions.
1. Calls per question, and the cause of the worse mixed Kannada result.
2. The recognition test with names, and voice questions from recording to answer.
3. New questions, then the sealed set once. A native speaker has not checked any answer.

## Files

`dev.json` is the development set. `runs/` has the raw results, `judges/` the blind packets, verdicts and key, `lab/` the scripts with
fixed local paths. Not in the repository: the sealed set, the synthetic audio (28 MB) and the vectors (5 MB). The reference texts in
`stt-human.json` come from FLEURS (Google, CC BY 4.0).
