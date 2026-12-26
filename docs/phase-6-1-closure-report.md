# Phase 6.1 closure

Written on 2026-12-26. Starting point: phase 6.1.1 (`283d3e9`, tag `phase-6-1-1-rc`). Its artifacts are unchanged. Final code:
`3cc8380`. All readers and questions are synthetic, and AI models wrote them. **No person checked a case, a label or an answer.**

**Result.** A question about the reader's own earlier words no longer gets a summary of the book in 44 of 45 test questions. The
answer shows the reader's exact words with date and chapter, and no model writes a sentence about the reader. The older memory
results did not get clearly worse, with one exception: fewer facts were stored in the one regression run.

## What changed

| Problem | Change |
| --- | --- |
| "What did I say about X?" got a summary of the book | A router: plain rules look for signs, one small call (`own_words_v1`) judges. It chooses the book, the reader's words, or both |
| Words without a memory were not found | The app reads the reader's own events, not only the memories |
| A stored English sentence can be wrong | The Memory page shows the reader's words first. The sentence stands below as "Serene's summary, which can be wrong" |
| Memories with an invented liking | "Likes", "loves", "enjoys" and "prefers" need a stated liking |
| Nothing fits | A fixed sentence says so. A failed check gives an error, not "nothing kept" |

## The three findings that were open

| Finding | Severity | Now |
| --- | --- | --- |
| Questions about own words got a book summary | High | Fixed, see the numbers |
| With a failed translation and three refused replies, the app could say "nothing kept" without a check | Medium | Fixed: the reader's events are always checked first |
| A failed check gave an error also when the question was about the book | Medium | Fixed: the normal answer comes |

Two independent AI reviews of the new code found no critical defect. They found 4 high ones, for example that "Remind me who Bimala is"
went to the reader's notes. All 4 are fixed and have tests. One medium finding stays open, see the limits.

## Numbers

**Router.** 64 development questions with the histories of 8 readers, raw events only. Correct means the right source and exactly the
right words. I used this set to improve the rules, so it does not show the quality on new questions.

| | First version | Second version | Final code |
| --- | --- | --- | --- |
| All: correct | 14/64 | 49/64 | 53/64 |
| Own words: correct | 10/45 | 39/45 | 42/45 |
| Both: correct | 0/8 | 5/8 | 5/8 |
| Book: correct | 4/11 | 5/11 | 6/11 |
| Own words: got a book summary | 6/45 | 2/45 | 1/45 |

**Known set of 6.1.1**, 180 questions. It was sealed for 6.1.1 and is only a regression set now.

| | 6.1.1, two repeats | Closure, one repeat |
| --- | --- | --- |
| Expected facts stored | 165/170 (161 in two earlier runs) | **156/170** |
| Useful note shown | 104/187, 56% | 49/93, 53% |
| Wrong note when none belongs | 4/117, 3.4% | 2/58, 3.4% |
| Notes shown that were right | 111/122, 91% | 52/58, 90% |
| Chat calls for each question | 1.47 | 1.46 |
| p50 / p95 | 2.18 s / 4.09 s | 2.33 s / 5.22 s |

The fall in stored facts can have two causes: the new rule about liking, and the variation between runs. One run cannot separate them.

**Speed with a long history.** With 5,000 events, a complete question about own words needs 0.2 s without the models (local database).

**Tests.** 432 backend tests pass. They cover other readers, other books, deleted, corrected and retracted words, and retries.

## Two experiments

1. **Router.** Five versions of the small prompt. The model alone gave the right words for 29, 38, 33, 50 and 56 of 64 questions. Kept: the
   fifth, with plain rules on the English question that the model writes.
2. **Better evidence for stored sentences. Rejected.** A second call checked each sentence against the reader's words. It found 13 to 14
   of 15 errors that I made by hand, but only 5 of 22 real ones, and it removed 16 of 147 good sentences. A plain rule for lost negations removed
   27 good sentences for 3 bad ones. The runs are in [`rejected-support-check`](reports/phase-6-1-closure/rejected-support-check). The code is not in the app.

The real errors were lost negations, a mix-up of the reader and a character, invented feelings, a question that became a statement,
and wrong translations. **These sentences can still be stored.** The reader sees their own words above them, can correct or delete them,
and no answer quotes the sentence.

## Limits

- Messages with a statement and a book question ("I noticed that she is nervous. Why does she take the money?") often get "not in the text". The
  search finds the wrong passages. This belongs to phase 6.2.
- After a deletion, all words of the same session without an active memory stay out of the answers. The app can then say that it has nothing.
- Goals of 6.1.1 that are still open: 90% useful notes, at most 2% wrong notes, no loss of speed.
