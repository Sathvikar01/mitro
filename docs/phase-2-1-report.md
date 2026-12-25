# Phase 2.1 report: does memory harm answers?

Written on 2026-12-26. All readers are synthetic. "Judge" means a fresh AI model that did not know
which version it read. **No person has checked these verdicts.**

## Short answer

- The old result "11 mistakes with memory against 7 without" does not prove harm. Four scenarios made
  the whole difference, and one sample of each answer is too little (exact test, p = 0.125).
- With 729 answers instead of 60, the difference was still not proved. In the final version, answers with
  memory had fewer mistakes: 31 of 185, against 38 of 185 without.
- One real defect was found: the model could write a wrong sentence **about the reader**. The new version
  removes this class, because it shows the reader's own words.
- Not all targets are met, see [Targets](#targets).

## What made 11 against 7

| Scenario | Cause |
| --- | --- |
| s08 | A wrong personal note. Memory did this |
| s11, s28 | Mistakes in the Kannada answer. The passage was right. The answer without memory had luck in this sample |
| s18 | The answer left out a part of the page |

Four scenarios were worse with memory and none was better. The old judge saw one answer for each side, but
the model gives a different answer at each call.

## What changed

| Change | Reason |
| --- | --- |
| Relevance uses the place in the book, shared words and nearness | Memories entered that had nothing to do with the question |
| The model names a memory, and the code writes the reminder with the reader's exact words | The model changed "grandfather" to "grandmother" |
| Citations match by words, without punctuation | Correct answers were refused |
| Two neighbour passages around a hit, and shorter answers | Missing context, and false details in long answers |

Each step and the rejected ones are in the [experiment log](experiments.md). The storage, the single
writer, the gate and the `older_than_correction` rule are the same as in phase 2.

### Relevance limit

`relevance.json` has 24 pairs of question and memory that belong together. The new limit finds 13 of
them and lets 11 others in. The old one found 12 and let 9 in. So the gain on these hard cases is small.
A looser limit brings more unwanted memories, and a stricter one loses needed ones. In the new
scenarios, unwanted memories in the prompt fell from 18 to 12 of 33.

## Comparison of three versions

62 scenarios: the 30 frozen ones of phase 2 and 32 new ones that another agent wrote. Each question was
asked three times with memory, and three times without it in each run. Four judges read the answers mixed and unmarked.

A = no memory. B = phase 2. C = phase 2.1 before the exact-words change.

| Answers with a mistake about the book | A | B | C |
| --- | --- | --- | --- |
| All | 85 of 360 (24%) | 56 of 185 (30%) | 51 of 184 (28%) |
| English | 32 of 238 | 20 of 122 | 17 of 121 |
| Kannada | 25 of 60 | 18 of 30 | 17 of 30 |
| Hindi | 28 of 62 | 18 of 33 | 17 of 33 |

| Difference for each scenario | Points | 95% range |
| --- | --- | --- |
| B − A | +6.7 | 0.0 to +13.7 |
| C − A | +4.1 | −3.2 to +11.5 |
| C − B | −2.6 | −8.9 to +3.7 |

- A small harm is possible. The sample cannot exclude it.
- Without memory the app answered "not in the text" 53 times, with memory 13 and 15 times. A refusal
  cannot contain a mistake. This explains a part of the difference.
- A question was answered in 53% (A), 57% (B) and 60% (C) of the cases.
- **Kannada and Hindi are the larger problem:** about half of these answers have a mistake, with and
  without memory. Many are small. A native speaker must confirm this.

| Wrong sentence about the reader | A | B | C |
| --- | --- | --- | --- |
| Answers | 3 | 6 | 10 |

This is why C was not released. In the released version no model writes such a sentence.

## The final version

The same 62 scenarios on the version with exact words (commit `e16ad69`). Three new judges read 370 answers, mixed and
unmarked. Verdicts: [`reports/memory-eval-final-judge.json`](reports/memory-eval-final-judge.json).

| | Without memory | With memory |
| --- | --- | --- |
| Mistake about the book | 38 of 185 (21%) | **31 of 185 (17%)** |
| English / Kannada / Hindi | 16 of 122, 12 of 30, 10 of 33 | 10 of 122, 10 of 30, 11 of 33 |
| Wrong sentence about the reader | 1 of 185 | **0 of 185** |
| Question answered in full | 114 of 185 | 127 of 185 |

The difference is −3.8 points, 95% range −9.2 to +2.2. So memory does not show harm here, and a benefit is
not proved. These rates are not comparable with the table above, because other judges read them.

## Targets

These were goals. The numbers come from fixed rules, or from the judges where the table says so.

| Goal | Phase 2 scenarios (30) | New scenarios (32) | Together | Met? |
| --- | --- | --- | --- | --- |
| Precision 95%, by evidence | 55 of 62 | 106 of 108 | 161 of 170 (94.7%) | Almost |
| Precision 95%, by judges | 57 of 62 | 105 of 108 | 162 of 170 (95.3%) | Yes, just |
| Expected facts stored 90% | 22 of 28 | 62 of 69 | 84 of 97 (87%) | **No** |
| Needed memory used 90% | 26 of 63 | 41 of 57 | 67 of 120 (56%) | **No** |
| Unwanted memory shown to the reader 0% | 3 of 15 | 3 of 33 | 6 of 48 (13%) | **No** |
| Unwanted memory in the prompt 0% | 3 of 15 | 12 of 33 | 15 of 48 (31%) | **No** |
| No loss of accuracy | | | 31 against 38 mistakes | No loss seen |
| Access by another reader | | | 0, in tests and live checks | Yes |
| A corrected memory comes back | | | 0, in tests and live checks | Yes |

- "Needed memory used" counts three answers for each scenario. In the phase 2 scenarios, version C had 34 of 63 and the
  final version 26 of 63. The search code is the same. In three scenarios the model stored a
  memory in other words, and then the search did not find it. This shows how much one run can differ.
- The main cause of low use is the search limit, which prefers silence. A likely next step is to search the
  reader's own words and not the sentence of the model. It was not tried, because it would have been tuned on
  the frozen cases.

Two of 372 answers failed the checks and gave an error (scenario i31, one with and one without memory).
An answer took 0.6 to 0.7 s (middle), with and without memory.

## Security of the `service_role` key

| Question | Finding |
| --- | --- |
| In the git history, the web bundle or the reports? | No, 0 matches |
| Anywhere else? | Yes. A local transcript of an earlier working session holds the old `anon` and `service_role` keys |
| Does the app use them? | No. It uses the new publishable key and a database role with few rights |
| What must happen? | The owner disables the old keys. [Steps](key-rotation.md) |

It was not done here, because only the owner can recover the project when a step fails.

## Limits

- The judges are AI models of one family. They can share the same mistakes.
- The results of the frozen sets for version C were known before the exact-words change. The change was
  made for the class of wrong sentences that the judges named, and tested on development cases. So the
  frozen sets are not fully independent of the released version. The final set of
  [phase 5](evaluation-report.md) is.
- Scenarios are short and invented. Real histories are longer and less clean.
