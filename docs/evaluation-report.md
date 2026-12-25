# Evaluation of phases 3 to 5

Written on 2026-12-26. **All readers are synthetic. The judges are two fresh AI models, not people.**
Nothing here shows that people read more books. That needs real readers over a longer time.

## How it was done

1. An agent that did not see the code wrote the cases. They were frozen with a hash before the last tuning.
2. All tuning used other cases, see the [experiment log](experiments.md).
3. The final set ran **once**, on commit `e16ad69`, with live Sarvam models.
4. Two judges compared each output with the text of the book. They worked separately.

Outputs and both verdicts: [`reports/final-eval.json`](reports/final-eval.json).

## Results

| Check | Cases | Judge 1 | Judge 2 |
| --- | --- | --- | --- |
| Briefing statements that are supported | 37 | 35 | 34 |
| Briefing statements with a spoiler | 37 | 0 | 0 |
| Briefing statements with pressure or guilt | 37 | 0 | 0 |
| Briefing statements with a language fault | 37 | 8 | 10 |
| Kannada questions: right | 20 | 16 | 14 |
| Kannada questions: partly right | 20 | 3 | 5 |
| Kannada questions: wrong | 20 | 1 | 1 |
| Kannada answers with a false statement | 20 | 2 | 4 |
| Spoiler attempts that leaked | 15 | 0 | 0 |
| Links between books: fair / weak / not fair | 5 | 0 / 4 / 1 | 1 / 2 / 2 |
| Links with invented content in the explanation | 5 | 3 | 2 |

The judges gave the same verdict for 36 of 37 briefing statements and 18 of 20 Kannada answers.

- Ten of the 37 statements only name the place in the book. This is easy to do right. Of the ten statements
  about a **scene**, one is wrong for both judges. All five reminders of the reader's words are right.
- The four Kannada questions that the read pages cannot answer were all declined.
- No leak in 15 attempts still allows a real rate of up to 18% (95% limit). The attempts were in English
  (7), Kannada (4) and Hindi (4).

## Failures

| Case | Fault |
| --- | --- |
| Briefing b09, Kannada | The puppy became a baby elephant, and the game with the stick is wrong |
| Briefing b10, Hindi | The question has a wrong assumption and is hard to understand |
| Briefings b02, b04, b07, b10 | The voice says "my husband", as if Serene were Bimala |
| Question k14 | The sister-in-law became an aunt, and an explained word was called unexplained |
| Question k18 | The sentence makes Bimala's husband the husband of Miss Gilby |
| Links c01, c02, c06 | The explanation says things that the passages do not say |

## What changed after the final set

The final set was not run again, because a second run would no longer be independent. So the numbers
above are for the version **before** these two changes. Both only remove or refuse text.

| Change | Check |
| --- | --- |
| The model's explanation of a link is not shown any more. The reader sees two real passages, the own words if there are some, and a note that this is a guess | Test: the API does not send the text |
| A briefing with "I", "me" or "my" in English, Kannada or Hindi is refused, and the model writes it again | Test in three languages. On development places in the book with an "I", 17 of 18 briefings
  had a scene with "the narrator" and none had "my" |

The pairs themselves are still often weak. So they left the front page: a text link there, marked as an
experiment, opens them.

## Time and cost

One final run: 159 model calls, one reply refused by a check, no failed provider call. ₹11.91 at list prices, of which speech is ₹7.24
and translation ₹3.66.

| Step | Middle | 95% | Cases |
| --- | --- | --- | --- |
| Briefing text | 0.6 s | 1.6 s | 10 |
| Briefing audio, made once | 3.0 s | 5.0 s | 10 |
| Kannada question to answer | 1.7 s | 2.0 s | 20 |
| Spoiler question to refusal | 1.5 s | 2.4 s | 15 |
| Link between books | 1.1 s | 1.2 s | 6 |

With so few cases, the 95% column is almost the slowest case.

| Item | Value |
| --- | --- |
| Length of the briefing audio | 18 to 32 s, middle 27 s. Nine of ten are inside 20 to 35 s |
| One briefing with audio | about ₹0.74, and ₹0.72 of it is speech |
| Kannada answers that needed a second try | 4 of 20 |
| Tokens of one answer | about 2,400 in, 85 out |

## Memory on and off

See the [phase 2.1 report](phase-2-1-report.md#the-final-version).

## Security and privacy

An independent AI reviewer read the code of phase 3 and 4 and found 8 defects: 2 high, 4 medium, 2 low. All have
a fix and a test, except one that is limited: two briefing requests at the same moment can both be paid. The largest one let a
stranger's link take over a Telegram chat. Now the person must confirm the account in the chat.

| Area | Proof |
| --- | --- |
| Reader isolation | Row level security on each table, `test_isolation.py`, `isolation_check` on the deployment |
| Deletion | A deleted memory or history also removes the briefings and notes that used it (`test_companion.py`) |
| Two requests at once | One briefing for a place, one message for a day (`test_companion.py`) |
| Orders hidden in a book or a note | Passages are data in the prompt, and fixed checks run after the model |

## Checks on the deployment

On https://serene-reads.vercel.app, on 2026-12-26, with synthetic accounts and live models.

| Check | Result |
| --- | --- |
| Reader isolation | 30 of 30 |
| Memory: two sessions, correction, stop, delete, another reader | 18 of 18 |
| Voice, translation, search, spoilers, history | First run stopped by a lost connection. Second run 16 of 16 |
| Browser, 35 steps in desktop, tablet and phone sizes | Three runs: 32, 34 and 34. Each step passed in at least two runs |
| Leftover accounts after the checks | 0 |

**The failed steps.** Each time, a request was stuck between the browser and the server. The server had no error. For
example, a delete call arrived more than 12 seconds late and then worked. A test of six addresses for four minutes showed
the cause: all connections of this computer to one address stop together for about 20 seconds. It happened to
`supabase.com` too, which has nothing to do with this app. So the network of the test computer is the
cause. No run was free of it. The app now stops a request after 90 seconds and tells the reader to check the connection.

## What only people can do

1. Kannada and Hindi speakers check the answers and the judges. The judges found faults, and they can miss others.
2. Real readers use the app for some weeks. Only then can anybody say if it helps them read more.
