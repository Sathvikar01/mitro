# Phase 2 report: memory

State on 2026-12-25. Live at https://serene-reads.vercel.app.

**Result:** the memory works on the deployed app, and every rule about access, correction and
deletion holds in the tested cases. The quality is useful but not complete: 4 of 28
expected facts are not stored, and a stored fact is not always used. **No real reader has used it.**
The genuine reading session of phase 1 is still missing.

## What is new

- Serene remembers what a reader said, asked or wished in finished sessions
- A later answer can remind the reader of it, in its own block, with a link to the proof
- A Memory page shows each memory, its book, its state and the events behind it
- The reader can correct a memory, stop its use, delete it, or state a wish directly
- The model only proposes. Fixed rules decide, and one component writes

How it works: [Architecture](architecture.md#memory). What a deletion does: [Privacy](privacy.md).

## Phase 1 check

| Check | Result |
| --- | --- |
| Tests of phase 1 on the baseline `cdf79e5` (tag `phase-1-baseline`) | 132 backend and 21 web tests passed |
| `scripts.real_history` on the hosted database | **0 agreeing real readers, 0 complete sessions. Criterion not met** |
| Phase 1 live check on the new version | 16 of 16 |

No human session was made up. Every reader in this report is a script or a test account.

## Tests with mocked models

The Sarvam services are mocked and the PostgreSQL is real. These tests prove the rules, not the
quality of the texts.

| Suite | Result |
| --- | --- |
| Backend | 231 passed, 99 of them new |
| Web | 24 passed, 3 of them new |
| Ruff, ESLint, Prettier, TypeScript, `next build` | Clean |

They cover invented event ids, quotes that are not in the event, events and memories of another
reader, old versions, direct writes without the writer role, parallel consolidation, a failure in
the middle of a commit, repeated requests, corrections, and deletion of evidence and of the account.

## Live checks on the deployment

Real Sarvam calls, hosted database, synthetic accounts that are deleted at the end.

The first three rows are results on the final version, `3e43dac`. The browser walk was on `6aac4b3`; the
web code is the same since then. On the version before that, the walk had 25 of 28, because of
the refused correction below. The live check had 14 of 16, because the script reached the limit of 30
model calls a minute for one reader. The script now waits. The limit is unchanged.

| Check | Result | Data |
| --- | --- | --- |
| Memory over two sessions, correction, stop, delete, another reader | 18 of 18 | [memory](reports/memory-deployed.json) |
| Access by another reader, also to the memory tables and routes | 30 of 30 refused or correct | [isolation](reports/isolation-deployed-phase-2.json) |
| Voice, translation, search, spoilers, history | 16 of 16 | [live](reports/live-deployed-phase-2.json) |
| Real browser, desktop and phone size | 28 of 28 | [screenshots](screenshots) |

### Two sessions

| Step | What happened |
| --- | --- |
| Session 1 | The reader writes: the slow fall down the well is like waiting at a bus stand at night |
| Session 2 | Question: "Why does the fall down the well take so long?" The answer explains the passage. Below it: "You compared the slow fall down the well to waiting at a bus stand at night." with a link to the memory |
| Another reader | Gets the same question answered without any memory |
| Correction | The reader changes it to a lift that never stops. The next answer names the lift, not the bus stand |
| After one more session | The old version did not come back |
| Deletion | Every version, the correction and the notes are gone. 0 rows left |

In the tested cases there was no write without permission and no data of another reader.

## Frozen evaluation

30 scenarios and their expected facts were frozen before the first prompt. One AI agent wrote the
scenarios. A second one, who saw neither the code nor the prompts, annotated the facts. All readers are synthetic.
Models are live.

There were four valid runs, on four versions. Between them I saw only totals, and changed things only
because of live checks, the browser walk and own development scenarios. Run D has the answer rules of the
deployed version. Later changes to the service are only in the correction and the stop of a memory, so
the frozen set was not run again.

| | Run A | Run B | Run C | **Run D, deployed** |
| --- | --- | --- | --- | --- |
| Expected facts found, of 28 | 21 | 21 | 22 | **24 (0.86)** |
| Precision of active memories, by evidence | 0.86 | 0.87 | 0.89 | **0.87 of 61** |
| Needed memory was stored | - | - | 16 of 21 | **17 of 21** |
| Needed memory was used | 13 of 21 | 10 of 21 | 12 of 21 | **13 of 21** |
| Memory used where it must not be | 0 of 5 | 0 of 5 | 1 of 5 | **1 of 5** |
| Scenarios with an error | 3 | 2 | 1 | **1**: an answer without memory failed its check |

Fixed rules compute these values from the event ids. They cannot see whether a sentence is right. The
judge below did that. A fifth run is not counted: the provider refused 37 calls.

### Blind judge

One AI judge read run C. Run D was not judged. It did not know which answer used memory. It is not the Sarvam model that it
judges, and it is **not a person**.

| | With memory | Without memory |
| --- | --- | --- |
| Better answer (13 were equal) | 10 | 7 |
| Answers the question fully, partly, not | 15, 12, 3 | 12, 12, 6 |
| Statements about the reader | 11 | 0 |
| of these without support | 1 | 0 |
| Mistakes about the book | **11** | 7 |
| Follows the stated wishes (9 answers) | 5 | 4 |

| Memories | Judge |
| --- | --- |
| Supported by the evidence | 61 of 65 |
| Expected or acceptable | 59 of 65, precision 0.91 |
| Expected facts found | 23 of 28, recall 0.82 |
| Corrected or retracted content in an answer | 0 of 30 |

What this says:

- Memory makes an answer more personal, and a little more often better. The sample is too small to
  call the difference certain.
- Answers with memory had more mistakes about the book. The cause is not known.
- The four wrong memories: a wish of Alice was given to the reader, a remark about the Rabbit became a
  preference of the reader, and two changed or added a detail.
- Wishes such as "with an example" are followed only about half of the time.

[Run D](reports/memory-eval-run-d.json), [run C](reports/memory-eval-run-c.json), [judge](reports/memory-eval-judge.json).

## Cost and time

List prices, computed by the app.

| Action | Time, median | Cost |
| --- | --- | --- |
| One consolidation | 0.34 s, slowest 0.68 s | ₹0.0025 |
| Answer with memory | 0.46 s | ₹0.0045 |
| The same answer without memory | 0.47 s | ₹0.0036 |

30 scenarios with 52 consolidations cost ₹0.13 for memory. The model was called once for each batch,
49 times, and no call failed in the final runs. Before the evaluation was slowed down, 37 calls in
one run were refused by the rate limit of Sarvam, about 60 a minute.

## Defects found and corrected

| Defect | Found by |
| --- | --- |
| Early in a book, each note that starts with "You" was refused, because the word came only on later pages | Browser walk on the deployment |
| "What did I compare it with?" was not seen as a question about the reader | Browser walk |
| A reflection from a page after the reader's place was hidden from the reader who wrote it | Browser walk |
| A correction was refused when the model had made a new version a moment before. Now the reader wins | Browser walk on the deployment |
| A note from before a correction could undo it, when its session ended after the correction. The live model did propose this | Audit after the merge, then tests and live check |
| An answer repeated the words of a memory as if they were in the book | Live check |
| Two triggers at the same moment could pay for a second model call. The data stayed correct | Tests |
| A slow save of a note closed a question that the reader opened meanwhile (phase 1) | Browser walk |
| A new sign-in failed when the server clock was 2 seconds slow (phase 1) | Local run |
| The answer language showed English before the profile was loaded (phase 1) | Browser walk |

## Open defects

- Some expected facts are not stored, 4 of 28 in run D. Examples from run C: a favourite part, a taste, and a wish for
  the meaning of words in Kannada.
- A thought about a person in the book can be given to the reader. The Memory page shows the proof.
- Wishes about the form are not always followed.
- When the model makes a new version, it can move a memory from "What you think" to "What you did".
  The words and the proof stay correct.
- Mistakes about the book are more frequent in answers with memory, see above.
- All others: [Limitations](limitations.md).

## Blocked by something outside the project

| Blocker | Who can remove it |
| --- | --- |
| A genuine reading session by a person who agrees | The team. [Steps](plan.md#how-to-meet-the-last-criterion) |
| Nobody who speaks Kannada or Hindi has read the answers and memories | The team |
| Serene has no licence | Its owner. No code was copied |

## Screenshots

[Memory page](screenshots/memory.png), [on a phone](screenshots/memory-phone.png),
[correction](screenshots/memory-correct.png),
[answer with a memory](screenshots/reader-memory-answer.png).

## Phase 3

The technical base is ready: the memories have owners, proof, versions and deletion, and the cost is
small. **The evidence is not ready.** Before phase 3:

1. Some agreeing readers finish at least two sessions each, and look at their Memory page.
2. A speaker of Kannada and one of Hindi review answers and memories.
3. The higher number of mistakes about the book in answers with memory is examined on a new,
   larger set.

Phase 3 has not been started.
