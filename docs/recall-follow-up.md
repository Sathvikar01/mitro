# Finding the earlier note

A reader can write “I trust the stranger” and later add “That was a mistake.”
A search for the stranger can miss the second note. A separate dream summary is no longer
necessary to offer both notes to the selector.

- PostgreSQL computes the next visible event in the same book and session after the existing
  reader, time, page, deletion and correction filters. With stored source vectors, up to
  eight leading candidates can bring their immediate follow-ups into consideration.
- Within 15 minutes, a weaker follow-up can receive 60% of the difference between its
  score and the preceding score. A boost cannot pass through a chain. If session IDs
  are absent, the book and time limit still apply. The public replay has no session IDs.
- For questions about change, retrieve up to three explicit first impressions from the full
  visible history. Keep up to two in the final eight. For two-part questions, also look for
  an earlier mention of a subject shared by the question and the leading note.
  Existing memory links can still supply both ends of a verified update.
- Ranking uses rare words, adjacent word pairs and common English suffixes.
  The selector still sees at most eight original notes. It can reject a bad match.
  Retrieval creates no facts, memory links, new model stages or background jobs.
- Checkpoints now use a keyed lookup per event. Highlights join on their native UUID after a
  format check. This avoids repeated scans on long histories. No extra index migration is needed
  beyond the [source vector migration](../supabase/migrations/20261229000000_source_vectors.sql).

## Evaluation

The [original protocol](../backend/evals/recall/README.md) defines the thresholds and
pinned baseline. Development experiments used conversations 0 and 1. The initial change
to word endings alone with the database fix reached 719 versus 595 of 1,289, short of
the ten-point target. Development then favored adjacent terms and one-step follow-ups.
Conversations 2–9 and the independent diaries have been used before. These results are
paired regression measurements. They cannot serve as a fresh blind test.

| Set | Questions | Original complete | Revised complete | Original multi | Revised multi | Revised p95 |
|---|---:|---:|---:|---:|---:|---:|
| LoCoMo, no summaries | 1289 | 589 | 780 | 26/344 | 57/344 | 56.5 ms |
| LoCoMo, full summaries | 1289 | 593 | 780 | 36/344 | 57/344 | 68.3 ms |
| LongMemEval transfer | 416 | 286 | 319 | 188/293 | 213/293 | 38.0 ms |
| Diaries with index | 29 | 26 | 29 | 11/14 | 14/14 | 11.0 ms |
| Diaries without index | 29 | 26 | 29 | 11/14 | 14/14 | 25.1 ms |
| Change questions without index | 24 | 17 | 17 | 12/19 | 13/19 | 27.5 ms |

The primary gain was **14.82 percentage points**. The paired 95% interval from resampling
eight conversations was +13.17 to +16.43 points. All eight conversations improved.
There were 204 wins and 13 losses. The point estimate clears the original ten-point target.
The interval describes variation across these histories. It cannot correct for repeated
experimentation on a known test set.

- The 95th percentile for local retrieval fell from 394.3 to 56.5 ms, below 100 ms.
  This measures local SQL and ranking with replayed vectors. Other tests ran concurrently
  during part of the comparison. The times exclude remote calls and model execution.
- The index used 5,094 source inputs at write time and zero at read time. The original
  used 91,990 at read time. This saves 94.5% of source inputs under this workload.
  At low read frequency, the extra writes could cost more.
- Both settings recovered the garden prediction, the skipped story and the bookmark.
  The diaries had four additional questions with no gold evidence. Retrieval cannot
  measure correct abstention on those questions.
- The separate change set tied at 17 of 24, with four gains and four losses.
  The revised version missed all evidence once. Two unrelated notes can still be
  impossible to connect. A nearby note can also start another topic.
  The [earlier selector scores](evolution-recall.md) refer to their frozen candidates.
- The affected backend suites passed 568 tests, including the new long-gap outage and
  session boundary cases. No visibility failures appeared in those checks.
  Ruff and formatting checks passed. The tests use a local database and simulated services.

See [aggregate results](reports/recall-follow-up.json) for exclusions, paired counts and
transfer categories. Reuse the original protocol with three workers for the primary and
control runs, one for transfer and zero for diaries. For the extra diary runs use the
`books` and `evolution` splits with `RECALL_NO_INDEX=1`. Give each run its own name.
Use `scripts.recall_score.score` with the corresponding file prefix, split IDs and
summary flag. The harness now records source inputs explicitly, independent of file names.

## Decision

Keep the retrieval changes. The index qualifies for further local trials. The product
default stays off until live multilingual checks can measure quality and cost. The last
Sarvam check returned `insufficient_quota_error`. No remote migration or deployment ran.
