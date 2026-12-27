# Phase 6.4: links between two books

27 December 2026. Branch `feature/6-4-cross-book`. Not merged and not deployed. Cost: ₹0. No call to Sarvam was made.

**Result.** The false explanations are gone, because no model writes text any more. The usefulness of the
links is **not established**: in four books that nobody had looked at, the check found no link to show. So the
feature is an experiment, and the library page does not link to it or pay for it.

## Why the old links were poor

The earlier final set had 0 or 1 fair links of 5, by two AI judges.

| Question | Finding | Evidence |
| --- | --- | --- |
| Retrieval? | **The first cause.** The nearest vectors are the same things and moods, not the same thought | [Four searches](four-searches.txt) over both whole books |
| Same words or things? | Yes. Two keys, two cakes, "lost" and "lost". Shared words, vectors, corrected vectors and a mix of both all fail in the same way | the same |
| Too little context? | A small part. Whole passages were given, but the passages had nothing in common | `final-eval.json`, c01 to c06 |
| Unsupported explanation? | **The second cause.** Asked for a link, the model stretched one: invented content in 2 or 3 of 5 | `judge_1`, `judge_2` |

More pairs (E9c), a stricter check (E9) and a start from the reader's remark (E9b) had not helped, because they
kept both causes. See the [experiment log](../../experiments.md).

## How it works now

1. **Situation, not words.** `themes.py` has 21 human situations, for example "being sure or unsure of who
   you are". Each has two sides and a few sentence patterns. Only read passages are searched.
2. **One passage, one question.** The model gets single passages without the book title and answers 1, 2
   or 0. It is not told that a link is wanted. One call for at most 12 passages, at most once in 20 hours. An
   answer is stored, so the same question is not paid again.
3. **The code decides.** Both passages must have a clear answer, and each quote must be in its passage. A double or
   unclear answer gives no link. At most two links for one look.
4. **Fixed words.** The card shows both titles, a whole sentence of each book, and a fixed sentence: what both share, or
   where they differ. It says that this is a guess of Mitro. Each quote opens its passage and does not move
   the saved place. "This does not fit" removes the link for good.

## The checks of quality

Two AI reviewers (Opus 5.6 and Astra 6.3) stood in for the production model. They answered blind, passage by passage,
and then judged each link that their own answers would show. **They are not readers, and not the production model.**

| Check | Proposals | Opus: good / weak / wrong / not shown | Astra: good / weak / wrong / not shown |
| --- | --- | --- | --- |
| [First search](first-search.json), books of the design | 18 | 1 / 4 / 0 / 13 | 0 / 4 / 0 / 14 |
| First search, 4 other novels | 12 | 0 / 1 / 0 / 11 | 1 / 0 / 0 / 11 |
| [Final search](../../../backend/evals/companion/situations.json), books of the design | 8 | 1 / 3 / 0 / 4 | 0 / 2 / 1 / 5 |
| **Final search, 4 fresh novels** | 12 | **0 / 0 / 0 / 12** | **0 / 0 / 0 / 12** |

- After the first check the search was changed once and then frozen. The first four novels were then no longer fresh.
- The change removed broken quotes and gave fewer proposals. It did **not** give more good links.
- The two reviewers gave the same answer for 35 of 40 passages.
- The one link that Astra called wrong is `whole-3`: "unjust" was said, but the complaint was about bad taste.
- The remaining problem is the search: a sentence with the right words often does not show the situation.

## The checks of the code

These prove the rules, not the quality.

| Case | Test |
| --- | --- |
| Meaningful: the same side in both books | `test_the_same_side_is_said_as_the_same` |
| Contradiction: two sides, and the right book for each | `test_a_connection_shows_both_books_and_can_be_dismissed` |
| Superficial: the same key on the same table | `test_shared_things_and_words_are_not_asked_about`, no call |
| Abstention: 12 kinds of unclear reply | `test_without_two_clear_answers_there_is_no_connection` |
| Reading boundary: both unread chapters ask "who am I" | `test_an_unread_passage_is_not_used` |
| Another reader sees and removes nothing | `test_another_reader_sees_and_removes_nothing`, `test_a_stranger_cannot_touch_the_companion` |
| Quote and link belong to the same passage | the first test, and the browser walk |
| No repeated question, cut reply, failed call | `test_a_later_look_keeps_the_answers` and two more |
| Saved answers give the same links again | `test_the_saved_check_gives_the_same_links_again` |

## Test results

These checks show that the rules hold. They do not show that the links are useful.

| Check | Result |
|---|---|
| Backend tests | 497 of 497 pass |
| Web format, lint, types, 36 tests, build | pass |
| Browser walk with a fake model, desktop and phone | 16 of 16 steps pass on each |
| Migration and its rollback, two times on a small copy of the table | pass |
| Paid model calls | 0 |

The screenshots use a fake model that says yes to these passages. They show the layout, not the quality.

![Desktop](11-connection-desktop.png)

![Phone](11-connection-phone.png)

## Reviews

Both reviewers read the code twice. Fixed: broken quotes at "Mr." and at the cut of a long passage, all pairs held in
memory, pairs lost when a third book is open, repeated answers that passed the gate, long titles that broke the
save, slow search, questions lost after a cut reply, a third link that was never shown, and a reader's note from another scene.
Not changed: when the strongest sentences of two books are equal, the next one is not tried. The gate uses only the
number of an answer, so a wrong reason beside a clear number still counts.

## Limits

- No live run with the production model. Its answers can be worse than those of the reviewers.
- The patterns are English. A book in another language gives no link.
- Most looks will end with nothing. The page says so.
- A preface inside a book file counts as text of the book.
- The daily limit is checked before the call as before. PR #25 holds the cost first, and both change that line in
  `connections.py`: keep `enforce_limits(conn, reader_id, sarvam, log, HOLD_CONNECTION)`.

## What would settle it

About 20 real looks with the production model cost about ₹1 (estimate from the prompt size), and then two or three
people read the links. Keep the feature only when at least half of the shown links are useful to them.

## To deploy, after approval

1. Apply `supabase/migrations/20261227170000_connection_answers.sql`. It adds one column.
2. Deploy. The way back: `vercel rollback`, then `supabase/rollback/20261227170000_connection_answers.sql`.
