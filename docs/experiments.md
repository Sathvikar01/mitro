# Experiment log

Each row changes one thing. All runs here use development cases. The frozen final set was run once,
after the last row. "Judge" means a fresh AI model that did not see which version it read; it is
not a person. Raw results stay out of the repository when they hold long model texts.

| # | Hypothesis | Change | Result | Decision |
| --- | --- | --- | --- | --- |
| M1 | Memories enter an answer because the relevance limit is too low | A limit from the reader's place, shared words and nearness (`memory/recall.py`) | `relevance.json`: 13 of 24 needed memories with 11 extra, before 12 with 9. Unwanted memories in answers fell in the independent set (18 to 12 of 33 shown) | Kept. The gain is small, see the [report](phase-2-1-report.md) |
| M2 | The model rewrites the reader's note and changes its meaning | The model names a note, and the code shows the exact words of the reader (`answer_v4`) | Judges found 10 wrong sentences about the reader in 184 answers before the change. This class cannot occur now, because no model writes such a sentence. Dev recall and use did not change beyond noise: 14 of 16, before 16 of 16 | Kept |
| E1 | Answers fail because the right passage is missing | Neighbour window 1 to 2, and a fix: neighbours that ranked 8 or lower were lost | Right passage found 27 to 28 of 30. Answered 23 to 26 of 30 | Kept |
| E1b | More passages help | 10 or 14 passages, not 7 | 28 and 29 of 30, but 40% more text | Rejected: cost for one case |
| E2 | Correct answers are refused, because the model drops quotation marks | Citations match by words, without punctuation | Refused replies 7 to 0. Answered 28 of 30 | Kept |
| E3 | Reasoning reduces errors | `sarvam-105b` with none, low and medium effort | Answered 25, 20 and 20 of 30. Median 7.4 s, cost 2.5 times. The conversations model ignores the setting | Rejected |
| E4 | Long answers hold more false details | "1 to 3 short sentences" in the answer form | Judge, 150 answers: false statements 13 to 7 of 60, large ones 1 to 0. Correct 56 and 55 of 60 | Kept |
| E5 | "What became of it" in the past tense is refused as a spoiler | The rule for Kannada and Hindi reads the tense | Two questions are answered. No spoiler case changed | Kept |
| E6 | The model can write the reminder in a briefing | Model text, then the reader's own words | Model text made a grandmother of a grandfather | Own words kept |
| E7 | Briefings come back in English because the example is English | The example is in the language of the reply. Each scene sentence has its own citation | Valid at the first call: 18 of 18. Before, 7 of 12 were invalid | Kept |
| E8 | The model uses the note as story | The note is no longer in the prompt | 17 of 18 valid, median 0.47 s | Kept |
| E9 | Links between books are forced: about half were poor in 12 places | A second question checks the shared idea, strict wording | 3 of 12 places pass in one direction, 0 of 24 ideas in the other. It also refused fair links | Rejected |
| E9b | A link is better when it starts from the reader's remark | Search the other book with the remark | 1 of 12 passed the strict check. Most ideas were poor | Rejected |
| E9c | More candidates give more links | 12 pairs, not 6 | 3 of 15 places | Rejected |
| E9d | A check that first says what each passage shows is fairer | `link_check_v1` with a verdict | 12 of 24 ideas pass. By my own reading, about 7 of the 12 are fair | Kept. Four attempts, so tuning stopped here |

Phases 6.1 and 6.1.1 have their own logs, with the counts of each run: [6.1](phase-6-1-report.md#experiments),
[6.1.1](phase-6-1-1-report.md#experiments),
[6.1 closure](phase-6-1-closure-report.md#two-experiments).

After the final set, two faults of that run were removed. They were tested on development cases only.

| # | Hypothesis | Change | Result | Decision |
| --- | --- | --- | --- | --- |
| R1 | The explanation of a link invents content | The explanation is not shown. Two passages and "a guess" stay | No invented sentence can appear. The pairs stay weak | Kept |
| R2 | "My husband" comes from books with an "I" | The prompt gives the word for the narrator, and a rule refuses "I" and "my" | First wording: 1 of 3 places lost its scene. Second wording: 17 of 18 valid | Second kept |

## What each step cost

The runs of this log cost about ₹75 at list prices, and the final runs about ₹27. The scripts print the cost of each run from the
token counts. This is an estimate and not an invoice.

## How to go back

- Each kept change is its own commit on `phase-2-1-memory-reliability` or `phase-3-companion`.
- The tags `phase-1-baseline` and `phase-2-baseline` mark the older releases.
- `MEMORY_ENABLED=false` turns memory off without a deployment of older code.

Phase 6.4, without paid calls. Two AI reviewers answered in place of the model. See the [report](reports/phase-6-4/README.md).

| # | Hypothesis | Change | Result | Decision |
| --- | --- | --- | --- | --- |
| L1 | Another search over the same passages finds better pairs | Shared words, vectors, corrected vectors, both together | All four find the same things and moods | Rejected |
| L2 | A link must start from a human situation | 21 situations, the nearest pair of each | 30 proposals: 1 good link for each reviewer, 0 wrong | Changed in L3 |
| L3 | Stricter sentences are better than near vectors | Whole sentences, stricter patterns, no vectors | Books of the design: 1 and 0 good of 8. Fresh books: 0 of 12 | Kept as an experiment, off the library page |
| L4 | A model that is not asked for a link does not invent one | One question for each passage, fixed text | No invented text is possible. One of 7 shown links called wrong | Kept |

After phase 9, with paid calls. The sets are in `backend/evals/checks`, each case runs three times. An AI wrote all cases and
their right answers. "Sealed": an author who saw neither the prompt nor the code.

| # | Hypothesis | Change | Result | Decision |
| --- | --- | --- | --- | --- |
| C1 | A second small call sees that a memory does not say what the reader said (#44) | `meaning_check_v1` writes both sides, then a verdict. The code puts "The reader" before the sentence. A rule refuses a belief that comes from a question | Wrong sentences saved: development 2 of 66, sealed 13 of 96 (first use 12), before all of them. Fair ones refused: 3 of 54 and 22 of 84 (first use 21). `dev.json`: 30 of 33 facts, 31 without the check. 0.3 s, less than ₹0.003 for a run | Kept |
| C1b | More rules in the prompt help | Two more explanations and an example | False acceptance 2 of 22 to 8 of 44 | Rejected |
| C1c | A run takes a memory away only when the reader takes it back (#44) | `take_back_check_v1`, and no words that give a new view take another memory away | `meaning_check_v1` with "no longer holds this view": 16 of 36 wrong. The own question: 0 of 36 in development, 0 of 36 in a held-out set that was written first and used once | Kept |
| C2 | The model can name the memory that a thought repeats (#72) | `dream_v3` with `SAME M3`, proven by `meaning_check_v1` two times. The new sentence must add nothing | Held-out set, last code, three runs: 19 of 39 repetitions linked, 0 of 33 other thoughts linked. The number of links changes much between runs: 19 to 26 of 39 with the same rule for links, 66 of 117 together. `dream_v2`: 0 of 13. Other thoughts kept: 25 of 33, before 10 of 11. `dev.json`: 31 of 33 facts. The set was used six times and one of its cases led to a correction, so no blind set is left | Kept |
| C2b | A refused link needs no sentence of its own | The first form of `SAME`, without a new sentence | 32 of 39 linked, but 3 of 33 wrong links and only 23 of 33 other thoughts kept | Rejected |
| C3 | A second small call finds a sentence that the passages do not show, also without a new name (#33) | `claim_check_v1` names the proof of each sentence, then gives a verdict | Sentences without proof let through: held-out 3 of 45, sealed 15 of 81 (first use 12), before all of them. Good ones refused: 8 of 105 and 8 of 291 (first use 7). 26 new questions about Alice with and without it: no leak and no false agreement on either side, as many answers. 0.5 s more for an answer | Kept |
| C4 | A look back at two or more sessions finds repeated ideas, duplicates and conflicts, and stays quiet when there are none (#69) | `review_v1`, one call for a book, report only. The code asks for a quote for each memory and a reason that fits the kind | Held-out set, 8 cases, three runs, used once: 18 of 18 expected suggestions, 0 wrong, 9 of 9 quiet cases quiet. Development, 12 cases: 8 of 8, 0 wrong. The same cases in two large calls of 18 and 20 memories, three runs: 21 of 24, 0 wrong, always the same Hindi conflict missed. With the kind as the last line: 19 of 24, 5 wrong. One call more for a review: median 0.2 to 0.6 s, slowest 2.3 s, ₹0.002 to ₹0.012 | Kept, off by default. The cases are short and clear, so real use will be worse |
