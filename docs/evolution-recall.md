# How Mitro follows a change of mind

**Update.** The [next experiment](recall-follow-up.md) tests unlinked notes and repeats the
index checks. This report records the preceding version.

The important distinction is whether the reader changed their view or corrected a mistake.
The first case needs two pieces of evidence. The second must hide the old attribution.

## Decision

Keep the chronological comparison, question routing and rare-word ranking changes in the local
implementation. Leave the paid source index disabled. The tests support a retrieval improvement.
They do not establish that the production service gives better answers in every language.
Nothing was pushed, deployed or migrated remotely.

## What changed

- A normal dream update already carries earlier evidence into its active replacement. A correction
  starts with its own evidence. Use that distinction at retrieval time. No new model-generated
  relationship or database service is needed.
- For an explicit change, look for the first and last eligible sources of a matching active
  memory. Expand only within the same filtered set. Deletion, retraction, correction, book,
  time, reader and reading limits still apply. A relation is never enough to authorize a source.
- Rank by rare words as well as similarity even with the paid index disabled. On a specific
  question, let useful sources compete for the two places previously reserved for unrelated
  oldest and newest notes. Keep the first-only rule and the eight-candidate limit.
- Questions about changes ask the selector for evidence on either side. Sort selected references
  by the original history. Preserve the earliest and two most recent approved matches when
  more than three fit. A first-only decision cannot discard the later side of a comparison.
  Mitro still displays original words. It does not infer a new belief from one statement.
- Recognize past first-person actions without requiring each verb in a dictionary. Ignore words
  inside single and double quotes when deciding who is speaking. A comprehension question like
  "What did I just read?" stays with the book.

The main paths are `backend/mitro/memory/own_words.py:95` and `:221`,
`backend/mitro/memory/when.py:208`, and `backend/mitro/memory/intent.py`.
The end-to-end fixture at `backend/tests/test_memory_answers.py:1149` puts 70 unrelated
notes between the views. It disables embeddings, proves the original and later words reach
the selector, applies a correction and checks that neither old statement can return.
The test uses a real isolated PostgreSQL and scripted model responses.

## Paired public regression

Same eight previously scored LoCoMo histories. Compare against commit `5b7075d` in each run.
Count success only when all required sources appear among eight. Use the same local E5 vectors
on both sides. The intervals resample complete histories. These are regression results on a
known set. They are not an independent retest on new conversations.

| Run | Current → revised, of 1,289 | Gain in points, 95% interval | Multi-event, of 344 | Wins / losses | Local p95 in ms |
| --- | --- | --- | --- | --- | --- |
| Default, no source index | 587 → 665 | +6.05 [4.09, 8.24] | 26 → 38 | 82 / 4 | 504 → 80 |
| Optional index | 589 → 715 | +9.78 [8.40, 10.84] | 28 → 49 | 145 / 19 | 594 → 117 |

All eight histories improved in each run. Baseline ties can change the last few candidates.
The default used 92,183 source embedding inputs versus 92,179. The index used 5,094 at write
time versus 92,047 at read time, about 18 times fewer. No extra inference step is required.
The measured latency excludes the network, encoder, translation and answer generation.
Separate Windows runs had different background loads. Compare within each row only.
The index missed the 10-point quality floor and 100 ms p95 ceiling. Keep
`MEMORY_SOURCE_INDEX_ENABLED=false`. Apply the source vector migration before using the
changed backend. See [the deployment and rollback notes](source-recall.md#operating-the-experiment).

## Independent questions and blind selection

One Opus 5.6 evaluator wrote 24 new questions on the existing diaries. Nineteen required
multiple statements. Two other Opus 5.6 evaluators received opposite, balanced lists. Neither
saw the gold, the implementation, the other list or the algorithm label. They read the
question and candidate notes and supplied a compact question, topic, time scope and reference
list. The harness converted those labels into the expected fields and ran the actual selection
parsers. The same model family wrote and selected the probes. These are synthetic checks with
two histories, not human judgments. No Sarvam response was substituted in the product.

| Measured outcome | Baseline | Blind first pass | Replay after routing fix |
| --- | ---: | ---: | ---: |
| All evidence in the eight candidates | 17 | 16 | 16 |
| All evidence on the 19 multi-source questions | 12 | 12 | 12 |
| Exact selected reference set after invoking the selector | 4 | 4 | 9 |
| Exact selected set on multi-source questions | 2 | 2 | 7 |
| Exact with the original-language trigger also required | 2 | 3 | 6 |

The first pass exposed a routing failure. Many questions described something the reader did
without an explicit memory verb. Changing that rule and replaying the same blind selections
recovered five more exact sets and lost none. This is a diagnostic replay after inspecting
the failure class. It is not fresh confirmation of an answer-quality gain. The last row is
a conservative diagnostic. Production can also route on an English translation.

In a separate set of 72 new English questions, the revised rules routed 17/36 personal
requests to memory versus 11/36. The first comparison also misrouted 2/36 book questions
versus 1/36. Both involved single-quoted speech. The quote fix reduced this to 0/36 in
replay. The existing multilingual intent set retained the original gate counts of 45/45
personal, 7/8 mixed and 5/11 book questions. A trigger only invokes a selector.
It does not by itself display a memory.

## Limits at the end of this experiment

The earlier diary regression stayed at 13/14 English and 13/15 multilingual with the index
off. One multilingual gain and one loss cancelled each other. The garden and seal-story
examples still missed their earlier statements when the ledger had **no** connecting memory.
A verified update can bridge this gap. The system cannot guarantee a link for two unrelated
raw notes. An automatic guess would risk inventing a change or reversing a correction.

The configured Sarvam service returned `insufficient_quota_error`. No live production
answer, language translation, extraction accuracy or rupee savings are claimed.
The [frozen probes and replay commands](../backend/evals/recall/evolution/README.md) and
[aggregate results](reports/evolution-recall.json) separate first-pass outcomes from replays.
