# Selection of the candidate of phase 6.1.1

Written before the sealed run. Only the two development sets decided. The code is fixed by the git tree of
`backend/serene_reads`: `d210878db89484925dc873e9ccce6b2e0f57ae2c`.

Offline replay with the real model. The first number is useful notes shown, the second is questions with a wrong
note although none belongs. The totals differ a little, because a failed reply is not counted.

| Design | Set of 6.1.1 | Set of 6.1 | Decision |
| --- | --- | --- | --- |
| B: phase 6.1, two calls before the answer | 18/57, 0/67 | 56/94, 0/92 | Baseline |
| C: similarity alone, best limit without a wrong note | 2 to 9 of 58 | | Rejected |
| One separate call, question in both languages | 34/57, 0/67 | | Replaced: still one more call for each question |
| One separate call with grades | 33 to 36/57, 6 to 7/67 | | Rejected |
| D: verdict in the answer call, short addition to the old prompt | 41/58, 11/68, 33 bad layouts | | Rejected |
| D: verdict in the answer call, own prompt | 42/58, 5/68 | 30/42, 6/46 | Kept |
| D with the check of phase 6.1 | 20/58, 0/68 | | Rejected: the check is too strict |
| D, only for shorter verdict lines | 25/58, 1/68 | 20/42, 0/46 | Rejected |
| E: D, then a check of chosen notes that sees the cited lines | 41/58, 2/68 | 29/42, 2/46 | Kept |
| E with a third verdict MAYBE | 42/58, 5/68 | | Rejected |
| E: similarity decides which questions need a model | skips 10% of questions at 90% recall | | Rejected |
| One call after the answer for all notes | 45/56, 29/62 | 38/40, 23/45 | Rejected |
| E with a limit of 0.61, question in its own language | 40/55, 4/67 | 30/41, 2/46 | Rejected |
| **F: E with a limit of 0.63, question in English** | 37/56, 1/62 | 30/40, 1/45 | **Selected** |

The limit is one number for all languages. It removes a third of the notes and keeps 87 of 91 useful ones.

The check gives the same verdict when it runs again (8 of 245 pairs differ). Temperature 0 and two or three votes
give no gain, so they are rejected.

Live runs of the candidate on the set of 6.1.1, with small corrections between them:

| Run | Useful | Wrong when none belongs | Note |
| --- | --- | --- | --- |
| F | 36/63 | 2/68 | |
| G | 31/62 | 2/67 | A new guard refused names of the book. Corrected |
| H | 33/63 | 7/68 | One wrong note came from a change that opened refused notes again. Removed |
| I, exact candidate, 2 repeats | 75/125 | 6/134 | 301 of 693 embedding calls failed at the provider, so the limit was often off |

On the set of 6.1, run F gave 31/47 and 2/46. **The expected result is about 55 to 60% useful and 3 to 5% wrong notes.
So the goals of 90% and 2% will probably fail.** No further prompt change is planned, because the last five
variants moved along the same trade between the two numbers.

## Rules of the sealed run

- One run for each side: phase-5-rc1, phase 6.1 (`e74677d`) and the candidate. Two repeats. The candidate also
  answers each question without memory.
- A run starts again only when it stops before it gives a count, or when more than 5% of the calls of one service
  fail at the provider. Then both runs are reported.
- No change of code, prompts or labels after the first count. A later correction of a defect is reported apart.
- Two sides are compared on the same questions. The judges do not see which side wrote an answer.
