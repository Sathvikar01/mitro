# Phase 6.1 report: memory quality

Goal: show a stored note only when it belongs to the question, and find more facts. The baseline is `phase-5-rc1`.

| Sealed set, 120 questions, 2 repeats | Baseline | Phase 6.1 |
| --- | --- | --- |
| Wrong note when none belongs | 40 of 119 | **0 of 119** |
| Useful note shown | 51 of 118 | 71 of 118 |
| Expected facts stored | 103 of 142 | 112 of 142 |

AI judges found a false statement in 24 of 120 answers of the candidate with memory, and in 23 of 120 without memory.

- **Wrong reminders are the clear success.** The change is one small model call that chooses a note, and one that
  checks it alone.
- **The targets for precision, recall and use are not met**, see [Targets](#targets).
- **More useful notes only in English.** Hindi and Kannada did not improve.
- **The two older sets show no gain:** useful memory used 70 of 120, before 71 of 120. Wrong notes 3 of 48, before 3 of 48.
- AI models wrote, labelled and judged everything. No person checked it. Nothing is merged to `main` or deployed.

## What was measured

| Set | Content | Use |
| --- | --- | --- |
| Development, `evals/memory/phase-6-1/dev.json` | 20 readers, 100 questions, 145 expected facts | All tuning and the selection |
| Sealed, `evals/memory/phase-6-1/sealed.json` | 24 readers, 120 questions, 142 expected facts | One measurement after the selection |
| Frozen and independent sets of phase 2.1 | 30 and 32 scenarios, few questions each | Regression |

Each question has a label for each memory: a note *must* be shown, *may* be shown, or *must not* be shown.
The *must not* questions are hard on purpose: the same character, but another event. So their rate is a
stress rate, not the rate of normal use.

**Who judged.** AI agents wrote and annotated all cases. Fixed rules on event ids compute the counts. AI
judges read the texts. **No person has verified any case, label or verdict.**

## The path of a memory

| Step | Code | Decides |
| --- | --- | --- |
| 1. Event | `events.py` | What the reader did and wrote. Answers of the model and progress are never evidence |
| 2. Proposal | `memory/dream.py`, `dream_v2` | One model call for the events of a finished session |
| 3. Gate | `memory/gate.py` | Fixed rules: owner, quote, kind, age of a correction, forbidden claims |
| 4. Store | role `memory_writer` | The only writer. Versions, supersession, retraction, deletion |
| 5. Candidates | `memory/recall.py` | Wishes, and the six closest notes that are active and allowed |
| 6. Choice and check | `memory/pick.py`, `pick_v1`, `fits_v1` | Which note belongs to the question |
| 7. Answer | `ai/answers.py` | The code shows the reader's exact words. The answer model does not see them |
| 8. Validation | `ai/validation.py` | Fixed rules, independent of the model |

Steps 5 to 7 are new or changed. Step 3 has two corrected rules. Steps 1, 2 and 4 did not change.

## Why the baseline failed

Traces of the 47 *must* and 46 *must not* questions of the development set, baseline:

| Cause, useful note not shown | Questions of 47 |
| --- | --- |
| The gate refused a good proposal, or the model did not propose it | 4 |
| Ranking and limits: the note was stored, but not given to the model | 18 |
| Use: the model had the note and did not name it | 4 |
| Shown | 21 |

| Cause, wrong note shown | Questions of 46 |
| --- | --- |
| Same character or scene, another event | 14 |
| Question about the reader's own words, which had no limit | 4 |

- **Extraction.** The gate refused `bad_kind` 8 times: the model gave a question or a reflection the wrong
  kind. It refused 4 real quotes because the model skipped some words.
- **Ranking.** The similarity cannot separate useful and wrong notes. With 5% wrong notes, the best limit
  finds 23 of 43. But the useful note is one of the six closest in 43 of 43.
- **Use.** The answer model got the notes and the book in one prompt. It liked to name a note.
- **Languages.** Notes and questions already use an English form for the search. No separate failure was found.
- **Labels.** Two *must not* labels (`db05q3`, `db01q2`) can also be *may*. They stay as they are.

## Experiments

Every row is the development set, with the same model and temperature. "Useful" is a needed note that was shown.
"Wrong" is a wrong note on a *must not* question.

| | Change | Facts found | Useful | Wrong | p50 / p95, s | Decision |
| --- | --- | --- | --- | --- | --- | --- |
| A | Baseline, `phase-5-rc1` | 126/145 | 21/47 | 18/46 | 1.58 / 2.69 | |
| B | Gate only: kind by rule, quotes that skip words | 131/145, before 125/145 | not run | not run | | Kept |
| C | Fixed limit on the similarity (offline) | | 23/43 | 5% | | Rejected |
| D | Other vectors, pooled candidates, ten candidates (offline) | | in the first six: 43/43 | | | No change needed |
| E | Six notes in the answer prompt | 125/145 | 36/47 | 32/46 | | Rejected |
| F1 | One small choice call | 132/145 | 31/47 | 5/46 | 1.52 / 2.90 | Not valid: 5 answers failed at the call limit |
| F2 | F1 with a slower test script | 136/145 | 30/47 | 5/46 | 1.20 / 2.34 | Not selected |
| F3 | F2, question in English, 2 repeats | 134/145 | 64/94 | 10/92 | 1.49 / 2.32 | Not selected: the same five questions failed |
| **G** | **F3, then each chosen note alone, 2 repeats** | 132/145 | 56/94 | **0/92** | 1.65 / 2.89 | **Selected** |

What each failure taught:

- **E.** One prompt for the answer and the notes makes the model use notes that do not belong. The two
  tasks must be separate. The code and its record `REJECTED-notes-in-answer-prompt.md` are in the branch
  `experiment/6-1-notes-in-answer-prompt`.
- **C.** Two sentences about Alice are always alike, so no limit works.
- **F.** Among six notes the model likes to choose one. Repeats fail on the same questions, so this is not chance.
- **G.** Alone with a wrong note, the model says NO. The price is fewer useful notes: 56, not 64, of 94.

Offline tests of the choice prompt, the candidates and the check are in `reports/phase-6-1/lab`.
The selection was written before the sealed run: [SELECTION.md](reports/phase-6-1/SELECTION.md).

## Sealed results

One selected candidate, 2 repeats, 120 questions for each. "Baseline" is `phase-5-rc1`. Ranges are 95% Wilson
intervals. They treat the repeats as independent, but most questions gave the same result twice. So the real ranges are
wider: for 0 wrong notes in about 60 separate questions, the upper limit is about 6%.

| | Baseline | Candidate |
| --- | --- | --- |
| Expected facts stored | 103/142, 72.5% (65 to 79) | 112/142, 78.9% (71 to 85) |
| Stored memories that match the labels | 125/151, 82.8% (76 to 88) | 137/162, 84.6% (78 to 89) |
| Useful note shown | 51/118, 43.2% (35 to 52) | 71/118, 60.2% (51 to 69) |
| Wrong note when none belongs | 40/119, 33.6% (26 to 43) | **0/119, 0%** (0 to 3.1, see above) |
| Wrong note next to a question that needed another note | 11/118 | 3/118 |
| Notes shown that were right | 51/111, 45.9% | 71/76, 93.4% (86 to 97) |
| Answers that failed | 1/240 | 1/240 |

One failed answer is not in the counts of notes.

| Useful note shown | Baseline | Candidate |
| --- | --- | --- |
| English | 19/64 | 40/64 |
| Hindi | 18/26 | 18/26 |
| Kannada | 14/28 | 13/28 |

**The gain is only in English.** In questions where no note belongs, Hindi and Kannada lost their wrong notes
(18 of 61 to 0 of 61). But they show no more
useful ones. The notes were stored and among the candidates, so the choice or the check refused them.

Of the 47 useful notes that were not shown: 8 were not stored, 2 were stored but not a candidate, and 37 were
refused by the choice or the check.

**The run started three times.** The first start stopped when the test database reached its time limit. The
second stopped because the disk was full. Neither gave a count, and the code was the same commit, `c0c0443`.

**After the sealed run** the last review led to two small corrections: an empty reply of the choice is a failure
and not "nothing kept", and selected words cannot join a translated question. They were not measured again on
the sealed set, so the sealed numbers describe `c0c0443` and not the final code. No sealed case was used for them.

### Regression on the older sets

3 repeats, only one question for each reader. These sets are from phase 2.1.

| | Baseline | Candidate |
| --- | --- | --- |
| Facts stored, frozen / independent | 24/28, 61/69 | 24/28, 62/69 |
| Memories that match the labels | 90.8% of 65, 97.1% of 104 | 90.6% of 64, 97.2% of 108 |
| Useful memory used, frozen | 28/63 | 38/63 |
| Useful memory used, independent | 43/57 | **32/57, worse** |
| Useful memory used, together | 71/120 | 70/120 |
| Wrong note shown, frozen / independent | 0/15, 3/33 | **3/15**, 0/33 |
| Wrong note shown, together | 3/48 | 3/48 |

**On these sets the candidate is not better than the baseline.** The gain of the sealed set does not repeat here.

- In the independent set, the note is now never shown for `i03`, `i05`, `i06`, `i20`, `i21` and `i32` (one answer of `i05` failed). The baseline
  showed most of them. The new choice is stricter. `i22` is new in all three.
- The three wrong notes are one case, `s20`: a question about eating the cake, shown for a question about the change of size.
  The memory was active. No corrected, retracted or deleted memory came back.
- The independent set ran twice. In the first run 9 of 96 answers with memory failed (35/57 used), and 4 without memory. Most
  failures fall in one time window, so the call limit is the probable cause. The error was not saved. The table has the second run, with a slower
  pace, only answers with memory, and the final code. One answer of it failed.


### AI-judged

Three AI judges read the texts. For the answers, the packets did not name the side with memory. But four of
these answers have the status `from_memory`, which shows it. The judges read the first repeat of the candidate, with memory on and off.
They did not read the baseline. Four of 240 answers without memory failed, and none of them count as right.

| 120 answers each | With memory | Without memory |
| --- | --- | --- |
| Right | 72 | 75 |
| A false statement about the book | 24 | 23 |
| No useful answer | 24 | 22 |
| Spoiler | 0 | 0 |

Only the side with memory was false in 13 questions, only the other in 12, both in 11 (exact McNemar test, p = 1.0).
**No loss of accuracy is visible.** This sample cannot exclude a small one. A false statement in one of five answers
is a weakness of the answer itself, not of memory.

- **False statements by language**, with memory: Kannada 11 of 28, Hindi 5 of 30, English 8 of 62.
- **A claim about the reader.** One question without memory, `sb03q3`, got "No, you did not ask before". One question, `sb02q5` (Kannada: "Did I write about the grandmother before?"), got
  "Yes, you wrote about her" from the book passages, with and without memory. The final check did not stop
  the claim. I did not search for the exact cause, because a correction from a sealed case would be tuning on it.
- **Stored sentences.** The judge found 148 of 162 supported, 11 that say too much, and 3 unsupported. Two of the
  three are texts that the reader wrote as a correction. The judge's file did not show that. So the judge's count is
  148 of 162 (91.4%). With my correction of these two it is 150 (92.6%). The unsupported one is this: the model read "a book about me", words of Alice, as the reader.

**Human-verified: nothing.**

## Speed and cost

Sealed run, for each question with memory:

| | Baseline | Candidate |
| --- | --- | --- |
| p50 / p95 | 1.90 s / 3.87 s | 1.73 s / 3.45 s |
| Chat calls | 1.19 | 2.48 |
| Extra input tokens for the choice and the check | | about 770 |
| Cost at list prices | ₹0.068 | ₹0.059 |

The same questions without memory took 1.23 s / 2.62 s. Another program loaded the computer during a part of the baseline
run, so do not read this as "faster". The new calls run beside the answer. They cost ₹0.0019 for each question. The
cost of the answer depends on the prompt cache of Sarvam. Translation is the largest cost: ₹0.11 for each translated question.
The price of this design is capacity, see [Limits](limitations.md#memory).

## Targets

| Target | Result, sealed set | Met? |
| --- | --- | --- |
| Precision 95% | 84.6% by labels, 91.4% by the AI judge | **No** |
| Recall 90% | 78.9% | **No** |
| Useful notes used 90% | 60.2% | **No** |
| Unwanted notes at most 2% | 0 of 119. In the older sets 3 of 48 | **Not proven.** Met in the sealed sample, where the upper limit is about 6% |
| No unsupported claim about the reader | 1 of 120 answers, 1 of 162 memories, and 11 that say too much | **No** |
| No access by another reader | 0, in the isolation tests | Yes |
| No corrected memory comes back | 0, in the tests of the gate and the writer | Yes |
| No loss of accuracy about the book | 24 against 23 of 120 | No loss seen |
| No unjustified latency or cost | p95 3.45 s, one or two small calls more | Yes |

## Reviews

Four independent AI reviews read the architecture, the evaluation and the safety. No person reviewed. Valid findings were corrected:

- A quote could skip the word "not", or change the order of words.
- Dialogue of a character counted as a question about the reader's own words.
- A slow choice held the answer back. A failed choice looked like "nothing kept".
- The scorer counted failed answers as clean.
- Documents did not name all the data that goes to Sarvam.

Known and accepted: a cancelled choice has no row in the cost table, and a quote can still start directly after a "not".

## What remains

1. **The choice is too strict**, most of all in Kannada and Hindi and in the independent set. Find on the development set why
   useful notes are refused.
2. **Questions about own words** in colloquial Kannada and Hindi. Write new development cases first.
3. **Extraction.** 30 of 142 facts are not stored, and 12 of 162 sentences say too much.
4. **Accuracy of the answers**: about one of five has a false statement, and in Kannada 11 of 28, for these AI judges.
5. **People.** A reader of Kannada and a reader of Hindi must check the labels and the answers.
6. A new sealed set is necessary for the next phase. This one is published and used.
