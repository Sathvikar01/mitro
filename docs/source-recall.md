# What Mitro should remember

**Update.** See [the latest retrieval tests](recall-follow-up.md) and the earlier
[change-of-mind experiment](evolution-recall.md). The results below describe the first experiment.

**Recommendation. Keep the event ledger. Make dreaming optional for finding evidence.**
An event records what a reader said at a time. A memory is one interpretation of that event.
A preference has a scope. A correction invalidates a claim. These four things have different lifetimes.

A reader writes that the garden should be peaceful. Forty pages later they describe the Queen giving orders.
When asked how the expectation changed, Mitro needs both passages from the diary. A single current belief
cannot supply the earlier expectation. Two similar notes about the Queen cannot supply it either.
When a reader explicitly corrects a mistaken attribution, however, replaying it as a past belief is wrong.
The difference between revision and correction matters more than a richer summary.

## What goes wrong today

| Stage at 5b7075d | Consequence |
| --- | --- |
| `backend/mitro/memory/dream.py:108` proposes claims, screens them, checks meaning and commits a checkpoint. A batch has up to 24 events. A crowded book provides at most 30 previous targets. | Missing a target can split one evolving idea into two active claims. A successfully processed event can have no semantic search key. The original event still exists. |
| `backend/mitro/memory/own_words.py:79` combines nearby memories, recent events, the first event and text matches. | A paraphrase of an old event without a summary has to survive that cut before its own meaning is scored. Keyword matches use prefixes and a fixed cap. |
| `backend/mitro/memory/own_words.py:178` embeds the surviving rows again. Two of eight places always go to the first and last rows. | Work repeats. During an embedding outage, unselected rows with no memory vector tie. Recency can discard a perfect name match. Multiple near duplicates can crowd out another part of the answer. |
| `backend/mitro/memory/recall.py:275` handles personal context for ordinary book questions. `backend/mitro/ai/answers.py:519` adds the newest supporting words. | The strongest support for this question can be older. Improving explicit look-back does not establish a benefit for ordinary book questions. |
| `backend/mitro/memory/review.py:260` works on related pages that already became memories. | Review can find relationships among saved claims. It cannot measure which original experiences the writer missed. |
| `backend/mitro/memory/intent.py:119` picks references after retrieval. | An answer model can discard correct evidence. A retrieval win is an upper bound on what the reader can benefit from. |

Preserve the existing separation of book evidence, reader words and preferences. Preserve the version journal,
the reader's veto, proof checks, no-memory sessions, reading limits and rechecking of past answers.
Mitro already has the most valuable part of a temporal database, its original events and their lineage.

## Evidence from other systems

- [LongMemEval](https://arxiv.org/abs/2410.10813) separates indexing, search and reading. It studies
  fine-grained records, expanded keys and time filters. This suggests adding ways to find an event
  without changing its payload.
- [Zep](https://arxiv.org/abs/2501.13956) maintains historical relationships in a temporal graph.
  Mitro already has event IDs, links and versions. Start with explicit relations in Postgres.
  An additional graph service would need to prove its benefit on multi-event questions.
- [Hindsight](https://arxiv.org/abs/2512.12818) distinguishes observations, summaries and beliefs.
  For this product, the source, a reader-approved statement and an inferred suggestion must remain
  distinguishable at read time. Inference cannot grant authority or silently become a fact.
- [An experiment on consolidation schedules](https://arxiv.org/abs/2605.12978) reports that utility
  can deteriorate as agents rewrite experience. Its tasks differ from reading. Test different
  batching schedules on identical histories before trusting a recurring rewrite.
- [LoCoMo](https://arxiv.org/abs/2402.17753) supplies long conversations with evidence annotations.
  Its labels make retrieval independently measurable without an LLM grading its own answers.

## The experiment

The app now builds the optional index during the existing dream transaction. It saves one nullable
768-dimensional source vector on the event checkpoint, about 3 KiB of vector values per indexed event.
It reuses a compatible target vector or joins the draft embedding batch. An otherwise empty draft
batch can cost one new embedding request. A pure highlight does not start a new embedding job.
A missing vector leaves the old live fallback in place. No backfill runs. The same embedding model
must serve writes and queries. Invalidate the derived vectors before changing the embedding space.

History joins now expand proof and support links together. A hidden event stays hidden even if
another link is active. A deleted event cascades to its checkpoint. Forgetting a memory clears
the source vectors for its evidence and support while keeping the anti-replay checkpoint.
Retraction hides the source and remains reversible. A failed write rolls back with its checkpoint.
The existing lease and writer lock own retries. No separate queue, vector service or model judge
is required. SQL still scans a reader's history. This experiment does not establish performance
for hundreds of thousands of notes.

The ranker uses both the original and translated query vectors when available. A rare shared word
adds at most 0.10 in total across the query. Each word counts once per visible candidate.
A selected passage adds 0.20. The first and last slots and first-occurrence rules remain.
Texts stay in chronological order. The index cannot authorize access, identify a preference,
write a fact, restore withdrawn words or answer a question by itself.

## Experiments and decision

Development on two public histories exposed a bad first idea. A full event vector search alone
found all sources in 112/230 cases, against 114/230 for the original. More candidates introduced
more plausible distractors. Repeated SQL scans also made the new path slow. A local EXPLAIN on
419 events showed 419 checkpoint scans. Materializing event links and source scores, and skipping
passage lookups for unanchored events, cut that sample from about 500 ms to 20 ms of execution.
A development sweep tested term weighting, rank fusion and removing the two reserved positions.
We retained the chronology contract. The revised paired run scored 133/230 against 115/230.
Old SQL ties explain why baseline counts can shift. No held-out source labels selected the weights.

### Paired results

Each success requires **every** labeled event among eight candidates. The same reader,
authorized evidence and query enter each pair. Intervals are paired percentile bootstrap
estimates over complete histories, 10,000 resamples. They describe these samples.
They do not cover model or domain uncertainty. Eight LoCoMo histories give few clusters.

| History | Questions | Existing | Revised | Gain in points (95% interval) | Wins / losses | All sources on multi-event questions, old → new |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| LoCoMo, no summary | 1289 | 587 | 680 | 7.21 (5.62 to 8.48) | 123 / 30 | 28 → 41 of 344 |
| LoCoMo, matching vector for every event | 1289 | 593 | 680 | 6.75 (4.14 to 9.33) | 117 / 30 | 36 → 41 of 344 |
| English diary | 14 | 13 | 13 | 0.00 | 0 / 0 | 7 → 7 of 8 |
| Multilingual diary | 15 | 13 | 14 | 6.67 | 1 / 0 | 4 → 5 of 6 |
| LongMemEval, regrouped | 416 | 286 | 310 | 5.77 (2.88 to 8.63) | 36 / 12 | 188 → 207 of 293 |
| LongMemEval, query embeddings down | 416 | 9 | 268 | 62.26 (58.19 to 66.34) | 260 / 1 | 0 → 174 of 293 |
| LoCoMo, no vectors anywhere | 1289 | 6 | 586 | 45.00 (43.17 to 46.56) | 584 / 4 | 0 → 21 of 344 |

### Interpretation

- **The full index misses the release threshold.** Complete LoCoMo retrieval rose from 45.5%
  to 52.8%. All eight conversations improved but 30 individual questions regressed.
  Any evidence rose from 746 to 836. Finding one source often leaves a second one missing.
  Only 41 of 344 multi-event questions had complete evidence. That is the most important failure.
- **The control changes the interpretation.** With an active memory vector for every turn,
  the new system still scored 680. The nearly identical gain points to ranking as an important
  contributor. The experiment does not show that storage caused the quality improvement.
  Its clearest benefit is avoiding repeated work.
- **The strongest improvement comes from an inexpensive fallback.** Without a query vector,
  the old ranker could discard matching candidates because they tied on similarity.
  Exact terms recover many of these cases. This supports enabling that fallback independently
  of the paid index. In LoCoMo it found all sources 586 times with no vectors, close to the
  old system's 587 with E5. Multi-event retrieval fell from 28 to 21 in that comparison.
  The existing intent and answer calls may still need a functioning provider.
- **Evidence of evolution is limited.** On the adapted LongMemEval set, complete retrieval
  on knowledge updates went from 62 to 66 of 72. Temporal reasoning went from 81 to 91 of 127.
  These counts say which statements reached the reader model. They do not show that the model
  knew which statement was current or when a belief changed.
- **Cost depends on reuse.** In the main run, the baseline requested 91,866 source embeddings.
  Indexing 5,094 sources once required 18.0 times fewer inputs. These are counts, not rupees,
  API calls or tokens. The p95 for a replayed query fell from 266 to 75 ms. With no useful
  look-backs, eager indexing costs more. At 71 source inputs per baseline question, a history
  this size needs about 72 questions to amortize the extra inputs in aggregate. Index only
  where reuse justifies it. No live cost or end-to-end latency was measured.

### Where the remaining evidence went

On 945 single-event LoCoMo questions the revised ranker recovered 639 complete sets, up from 559.
Of the 344 multi-event questions, it retrieved no relevant event in 147 cases, part of the
evidence in 156 and all the evidence in 41. Even a perfect reader of those eight notes would
still lack evidence for 303 questions. Improving only the final prompt cannot recover those events.

Both diary failures lost the earlier half of a change. In Alice probe 4, both systems recovered
the orders in the garden but missed the original prediction of a quiet place. In Jungle probe 8,
both found the reason to resume the seal story but missed the reason for skipping it.
The one new win was Jungle probe 5. The new list contained both the reader's expectation of
Kaa and the later observation. These are diagnostics after scoring. Do not tune on these diaries.

### Scope and limitations

The [public LoCoMo data](https://github.com/snap-research/locomo) supplied evidence IDs.
The runner excluded 393 of 1,682 held-out questions under the predeclared rules.
The [LongMemEval oracle data](https://huggingface.co/datasets/xiaowu0162/longmemeval)
provided user-turn evidence. Grouping different cases introduces distractors and artificial
chronology. We excluded 84 of 500 cases. Never combine these denominators or compare
these numbers with leaderboard QA scores. The outage test on LoCoMo reuses the eight
histories as a stress test. It is not a fresh holdout.

Two independent agents authored the diaries and gold without seeing implementation details.
The implementer could see those fixtures. They are synthetic transfer checks with no native
speaker validation. Four unanswerable diary questions were run and excluded from evidence
accuracy. No candidate list can demonstrate correct abstention. E5 replaced Sarvam because
the configured service returned `insufficient_quota_error`. The local runs never used
production reader data. No paid production answer or extraction result is reported.

## What to build after this experiment

**1. Keep an evidence timeline and a current view.** Use the existing versions, source links,
pins, preferences, book scope and timestamps. Give the reader two different actions when editing.
"I never meant that" removes the attribution from recall. "I changed my mind" closes its period
of validity. Never infer permission to resurface an earlier statement from the latter model guess.
Offer an explicit history question and reuse the journal's existing access checks. Current answers
get only the current version. Historical answers get only the permitted versions. Keep the
date of the statement distinct from a date mentioned in the story. Do not infer reading ability
from a question or a diagnosis from a passage.

**2. Retrieve a change as a unit.** First find one strong anchor. For a question about change,
spend the next place on a permitted earlier or later source in the same thread. Prefer an
explicit version or reader-made link. For an open question, look for the reader's subsequent
resolution. For an ordinary question, use the strongest supporting quote that matches the
question. A later "yes" is poor evidence on its own. Keep the evidence budget fixed.
A link supplies a search lead. The source must independently pass eligibility again.
Never import words from an unread page, another reader, a private session or a withdrawn source.
When the other side is missing, answer only the part that can be cited. Do not invent a change.

**3. Make dreaming compete against leaving the evidence alone.** First process explicit
preferences, corrections, forget requests and saved words deterministically. Keep the existing
checks on proposed claims. Queue only unresolved relationships, repeated ideas or explicit
requests for review. Use the current review suggestions as proposals. For each proposed link,
hide the newest supporting statement, ask whether its earlier evidence can now be found using
that statement as the query, and compare against a frozen set of unrelated and contradictory
examples. The held-out statement must never supply its own answer. Reject links that only
improve retrieval by adding duplicates or stale words. A later independent session, a reader
confirmation or an explicit correction is a stronger signal than another paraphrase from
the same model. Repetition in one session is one observation. No automatic profile rewriting.
This is a proposed experiment. It has not been validated here.

**4. Learn what to leave out.** On fresh, consented tests, randomly hide one optional prompt
note from one arm. Measure whether its presence improves a reader's ability to identify,
verify or correct their prior thought. Include ordinary questions where mentioning memory
is intrusive. Hold model, token budget and passages constant. Fit a single inclusion threshold
per route only after collecting enough examples. Never experiment on access checks or consent.
Track harmful mentions, missed useful recalls, false attributions, correct abstentions, p95 time
and actual rupees per useful answer, including failed dreams. Keep a no-memory baseline.

**Next release decision.** Replay the same unseen histories after each session and after
different batch boundaries. Include same-name characters across books, multilingual corrections,
late edits, support deletion, restored notes, time limits and missing evidence. Compare the current
writer, evidence alone and selective dreaming. Score the complete answer and cited words blind
with native speakers. Require no critical leaks or resurrected claims and no quality decline
in any language. Require the original quality gate on fresh data before enabling broad source
indexing. Refuse extra infrastructure until it improves the same paired cases under the same cost.

## Operating the experiment

Apply `supabase/migrations/20261229000000_source_vectors.sql` before running the changed
backend, even with indexing disabled. `MEMORY_SOURCE_INDEX_ENABLED` defaults to false.
The SQL history refactor and fallback during a query embedding outage run independently
of the flag. The follow-up also uses rare terms with working query vectors by default.
The flag controls storing and using the extra source vectors.
Disabling it stops new index writes and ignores existing source vectors. The migration
does not backfill. Returning to the previous backend before applying the rollback removes
the derived column. No user event needs to be replayed. No remote migration was applied.

The test server kept the index on for the first full backend run. The final fixtures use
the product default and explicitly enable it for indexing tests. The default has a separate
outage test. The rollback test removes the column and reapplies the migration in a transaction.

See [the experiment contract and commands](../backend/evals/recall/README.md) and
[the score file](reports/source-recall.json). Individual timings are environment-specific.
The checked-in file contains aggregates only.
