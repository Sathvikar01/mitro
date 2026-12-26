# Phase 6.1.1: better use of memory

Written on 2026-12-26. Compared: `phase-5-rc1` (`d605f09`), phase 6.1 (`e74677d`) and phase 6.1.1. Numbers in
brackets are 95% Wilson intervals. They treat the questions as independent. Six questions share one reader and each
question ran twice, so the true intervals are wider.

**Result.** On a new sealed set the app shows 104 of 187 useful notes. Phase 6.1 showed 65 of 188. The
number of chat calls fell from 2.53 to 1.47 for each question. Accuracy about the book did not change visibly.

**Three goals failed:** 90% useful notes (56%), at most 2% wrong notes in the final run (4 of 117, 3.4%), and no loss of speed (the median
answer takes 0.36 s longer than in phase 6.1). AI models wrote, labelled and judged everything. **No person checked any case,
label or verdict.** Nothing is merged to `main` or deployed.

## What changed

| Part | Phase 6.1 | Phase 6.1.1 |
| --- | --- | --- |
| Which notes the model sees | The six closest | The six closest, without notes that are far from the question (cosine below 0.63, one limit for all languages) |
| Who chooses | One call chooses before the answer, a second call checks | The answer call answers first, then says YES or NO for each note. A small call checks only a YES |
| What the choice knows | The question and English summaries | The question, the passages, the answer and the reader's own words in their own language |
| Kind of a memory | The model decides | The event decides: a statement is a thought, a question is a question, a wish is a preference |
| Claims about the reader's past | Common English wordings refused | Also "Yes, you wrote about her" in the three languages, and names that only a note has |

There is still one writer, one main model and a fixed gate at the end. The text of a note never enters the answer: the
app shows the note next to it. All prompts are below 100 lines (`answer_v5.md` has 68).

## Where useful notes were lost

Development questions with phase 6.1: 39 of 57 useful notes that reached the choice were refused.

1. **The choice was made too early.** It did not see the scene that the question is about, so it refused notes about the same
   scene in other words.
2. **Translation destroyed names.** Kannada and Hindi questions reached the choice as machine English. "Bimala" or "Dodo" was
   often a different word there. The English summary of the note also lost details. This is why only English improved in phase 6.1.
3. **The check did not see the answer.** With the cited lines it accepts more right notes and not more wrong ones.
4. **Kinds.** The model gave a question or a duty in Hindi (`चाहिए`) the kind of a wish, and the gate refused it.

Similarity is not the cause and not the cure. It separates useful and other notes only weakly (AUC 0.77 to 0.83). Above every
wrong note there are only 2 to 9 of 58 useful ones. So it can remove far notes, but it cannot choose.

**The claim "Yes, you wrote about the grandmother"** of phase 6.1 came with and without memory. The final check knew only
"you wrote earlier", with a word for the past next to the verb. In Kannada the object stands between them. The new rule was written
from the grammar and tested with new sentences. When every reply makes such a claim, the app says that it kept nothing.

## Experiments

All decisions used development sets. The table with each variant is in [SELECTION.md](reports/phase-6-1-1/SELECTION.md), and the
scripts, rejected prompts and runs are in the [lab record](reports/phase-6-1-1/lab/README.md).

| Architecture | Decision | Reason |
| --- | --- | --- |
| A: phase-5-rc1 | Baseline | Wrong notes for 24% of the questions without a fitting note |
| B: phase 6.1 | Baseline | Few wrong notes, but refuses most useful ones, two calls for each question |
| C: similarity only | Rejected | At most 9 of 58 useful notes without a wrong one |
| D: choice inside the answer call | Kept as a part | 42/58 useful, 5/68 wrong |
| E: check only when a note is chosen | Kept as a part | 41/58 useful, 2/68 wrong. Routing by similarity saves only 10% of the calls |
| **F: far notes removed, D, then E** | **Selected** | 37/56 useful, 1/62 wrong, fewest calls |

Explicit wishes about answers do not go through this choice. A fixed rule applies them, as in phase 6.1. In the lab a
separate call for them had no use.

## Sealed evaluation

30 synthetic readers, 180 questions, 170 expected facts, in English, Kannada, Hindi and mixed writing. Two AI agents wrote it, two others
labelled it alone. They agree on 169 of 180 verdicts. Where they differ, the label is "may" and does not count. Its hash was
saved before the first change of the code, and the [selection](reports/phase-6-1-1/SELECTION.md) was saved before the run. Two
repeats for each question.

| | phase-5-rc1 | Phase 6.1 | **Phase 6.1.1** |
| --- | --- | --- | --- |
| Expected facts stored | 149/170, 87.6% (82 to 92) | 160/170, 94.1% (90 to 97) | 165/170, 97.1% (93 to 99) |
| Stored memories that match the labels | 152/156, 97.4% | 163/167, 97.6% | 169/171, 98.8% (96 to 100) |
| Useful note shown | 67/187, 35.8% (29 to 43) | 65/188, 34.6% (28 to 42) | **104/187, 55.6% (48 to 63)** |
| Wrong note when none belongs | 28/118, 23.7% (17 to 32) | 2/116, 1.7% (0 to 6) | 4/117, 3.4% (1 to 8) |
| Notes shown that were right | 71/137, 51.8% | 67/73, 91.8% | 111/122, 91.0% (85 to 95) |
| Chat calls for each question | 1.21 | 2.53 | 1.47 |
| Cost for each question | ₹0.059 | ₹0.063 | ₹0.059 |
| Answers that failed | 1/360 | 3/360 | 2/360 |

| Useful note shown | phase-5-rc1 | Phase 6.1 | **Phase 6.1.1** | Wrong notes, 6.1.1 |
| --- | --- | --- | --- | --- |
| English | 28/48 | 21/48 | 24/48 | 0/30 |
| Kannada | 19/46 | 12/44 | **30/44** | 2/37 |
| Hindi | 8/46 | 8/46 | **28/45** | 1/28 |
| Mixed writing | 12/50 | 24/50 | 22/50 | 1/22 |

**Kannada and Hindi improve. English and mixed writing do not change clearly.** For mixed writing 14 of 50 useful notes were not among the
candidates. The limit of 0.63 is the probable cause: phase 6.1 lost none there. The limit kept 87 of 91 useful notes on the
development sets, so this did not show before.

Of the 83 useful notes that were not shown, 57 were refused by the choice or the check, 24 were not candidates and 2 were not
stored.

### All runs

A run was repeated when more than 5% of the calls of one service failed. This rule was written before the first run. The table above has the last run.
The final commit differs from the third run only in one point: both vectors of a translated question come from one call.

| Run | Problem | Useful | Wrong when none belongs |
| --- | --- | --- | --- |
| phase-5-rc1, first | 343 of 622 embedding calls and 45 of 111 storage calls failed | 40/172 | 13/104 |
| 6.1.1, first | 604 of 1419 embedding calls failed. The lab was faster than the limit of the provider | 97/188 | 0/117 |
| 6.1.1, second | An outage: 33 of 103 storage calls failed, 23 answers failed | 88/179 | 2/109 |
| 6.1.1, third | None | 102/188 | 2/117 |
| **6.1.1, final commit** | None | 104/187 | 4/117 |

The four runs of 6.1.1 agree: 49 to 56% useful, and 8 wrong of 460 together (1.7%).

### Judged by AI

**Answers.** Two judges read the first repeat of the third run, with and without memory, in random order. Three questions are left out,
because their status shows the side. The judges are the same model, so their agreement (343 of 354 verdicts, kappa 0.94) says little about
the truth.

| 177 answers each | With memory | Without memory |
| --- | --- | --- |
| Right, both judges | 108 | 106 |
| A false statement, both judges | 33 | 31 |
| A false statement, at least one judge | 38 | 33 |
| No useful answer, both judges | 27 | 38 |

Clearly false only with memory: 16 questions. Clearly false only without: 15. **No loss of accuracy is visible**, but this sample
cannot exclude a small one. In Kannada it is 18 against 12 of 64, in Hindi 9 against 11 of 69, in English 6 against 8 of 44. The
Kannada difference can be chance. It must be watched. No spoiler was found.

**Stored sentences.** One judge read 169 sentences with the reader's words, corrections included: 147 supported (87.0%, 81 to 91), 13 say
too much, 9 are not supported. Examples: a negation got lost, or an act of the reader became an act of a character. Three claim a
trait. The labels above compare the event and the kind, so they do not see such errors. **This is the weakest part of the
extraction, and this phase did not improve it.** A reminder shows the reader's exact words and not this sentence.

**Questions about own words.** At least eight questions of the kind "what did I say about this?" got a summary of the book. The
rule that finds such questions reads the English translation and missed them.

## Speed

The three versions answered the same 48 questions three times, in turns (B C A C B A A C B), on the same computer:

| | phase-5-rc1 | Phase 6.1 | Phase 6.1.1 |
| --- | --- | --- | --- |
| p50 | 1.73 s | 1.75 s | **2.12 s** |
| p95 | 2.95 s | 3.03 s | **4.19 s** |

**Phase 6.1.1 is slower.** Phase 6.1 chose the note beside the answer. Now the choice is a part of the answer, and the check
starts after it. The verdict lines also need time. One of the three runs of 6.1.1 had a p95 of 12.9 s, and the other two about 4 s. In
the sealed run, p50 / p95 were 2.18 s / 4.09 s. A check that needs more than 3 s is dropped, and the answer comes without a note.
A first test showed a larger loss (0.50 s), because of one more embedding call. That call is now joined with the other one.

## Older sets

These sets were known during earlier phases, so they show regressions and not the quality on new readers.

| | phase-5-rc1 | Phase 6.1 | Phase 6.1.1 |
| --- | --- | --- | --- |
| Sealed set of 6.1: facts stored | 103/142 | 112/142 | 130/142 |
| Sealed set of 6.1: useful note shown | 51/118 | 71/118 | 86/118 |
| Sealed set of 6.1: wrong note when none belongs | 40/119 | 0/119 | 0/119 |
| Independent set of 2.1: useful / wrong | 43/57, 3/33 | 32/57, 0/33 | 45/57, 0/33 |
| Frozen set of 2.1: useful / wrong | 28/63, 0/15 | 38/63, 3/15 | 37/63, **6/15** |

The six wrong notes are two cases with three repeats. "cat again" (about Dinah) is shown for "Who is Dinah?", and a question about eating a
cake is shown for a question about the change of size. In both cases a memory was deleted or retracted before. Those did not come back.

## Targets

| Target | Result | Met? |
| --- | --- | --- |
| Precision 95% | 98.8% by labels, 87.0% by the AI judge of the sentences | **No**, only by labels |
| Recall 90% | 97.1% | Yes in this sample. Phase 6.1 also has 94.1% here, so this set is easier than the last one |
| Useful notes used 90% | 55.6% | **No** |
| Unwanted notes at most 2% | 4/117, 3.4%. All four runs: 8/460, 1.7%. Older sets: 6/167 | **No** in the final run |
| Chat calls at most 1.5 | 1.47 | Yes |
| No loss of accuracy against no memory | 33 against 31 of 177 clearly false | No loss seen |
| No regression in cost | ₹0.059 against ₹0.063 | Yes |
| No regression in speed | p50 +0.36 s, p95 +1.2 s against phase 6.1 | **No** |
| No access by another reader, no corrected memory comes back, one writer | 0, in the tests | Yes |

**What limits the use of memory.** The same small model decides if a note belongs to a question. For 161 of 187 useful notes it has
the note and the question, but its verdict is not reliable at the border. Every change of the rules in five variants moved both
numbers together: more useful notes, more wrong ones. So no more prompt changes were made.

## Reviews

Two independent AI reviews of the code found 16 defects before the sealed run. 13 are corrected, most of them with a test. The most important:

- A failed check gave an error although the answer about the book was ready.
- The new rule against invented claims refused normal Hindi and Kannada answers.
- A name that only a note has could enter the answer.

Three are accepted. When all verdicts say NO, the app trusts them and says that it kept nothing. A trial that opened such
notes again showed a wrong one. When the check fails for a question about own words, the app gives an error and not "nothing kept". And with a failed
translation and three refused replies the app can say "nothing kept" without a check.

## What remains

1. The use of notes: 56%. Test a stronger model for the verdict only, or show a second note in a quieter form and let the reader decide.
2. The limit of 0.63 for mixed writing. Write new development cases first.
3. Sentences of the extraction that lose a negation or change who did something.
4. Questions about own words that the rule does not find.
5. Speed. Send the answer first and add the note later. This needs a change of the web app.
6. The embedding service allows about 50 calls a minute for the whole project. Above it, the search uses words only.
7. A reader of Kannada and a reader of Hindi must check labels and answers. A new sealed set is necessary for the next phase.
