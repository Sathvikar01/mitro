# Evaluation contract and holdout protocol

Two parts: how each result is recorded and scored, and how a fresh holdout for both domains is made. **No holdout exists.** This phase did
not make or open one. It extends the protocols in `docs/memory-phase-0/baseline.md`.

## Development scenarios

`backend/evals/phase2a/dev_reading.json` and `dev_work.json`: 24 synthetic cases each, 14 phenomena in both, 10 cases of the domain. A model
wrote them in this phase, in the knowledge of the contract. They test rules and the harness. They are **no evidence of quality**.

| Field | Meaning |
|---|---|
| `events` | `id, container, said_at, recorded_at, author, kind, words, context, private`, and `corrects` for a correction |
| `deleted` | Events that the user deletes at the end |
| `setting`, `here` | Data of the domain, and the place of the user. Only these two differ between domains |
| `expected` | The final memories, also closed ones: `status` is `active`, `superseded` or `ended`; `proof`, `support`, `ended_by`, `replaces`, `shown` |
| `forbidden` | States that must not exist. `refused_by`: a code of the contract, `visibility`, or `state` (only a comparison of final states finds it) |

The test gives a "yes" to every model question, so a deterministic rule must refuse alone. For `not_fair` and `not_closing` it gives a "no":
these cases need a real model, and the test does **not** show that a model gets them right.

## Result manifest

One file for each run. A run without these fields is not a result.

| Group | Fields |
|---|---|
| Identity | `schema_version`, `run_id`, `started_at`, `finished_at`, `domain`, `split` (`dev`, `val`, `holdout`, `regression`) |
| Code | `commit`, `dirty` (must be false for `val` and `holdout`), `lock_sha256`, `migrations` (last name) |
| Configuration | `settings` (each flag that changes behaviour, with its value), `is_shipped_configuration`, `limits`, `thresholds` |
| Prompts | `prompts`: job, id, `sha256` |
| Models | `models`: job, provider, model id **from the reply**, parameters, `space_id` for vectors |
| Data | `dataset`: name, `sha256`, number of users, cases, questions. `scorer_sha256`, `judge_prompt_sha256`, `judge_models` |
| Design | `arm`, `pair_id`, `repeat`, `seed`, `order` |
| Rows | One row for each unit, arm and repeat: `case_id`, `user_id`, `phenomenon`, raw output, final state, scores, `outcome` |
| Calls | `attempts`, `failed_calls`, tokens (null when unknown, never 0), cost and currency, latency p50 and p95 |
| Exclusions | Each excluded unit, with the reason. The planned number and the scored number |

`outcome` is `scored`, `model_failed`, `provider_failed` or `harness_failed`. The first three count in the denominator. Failures count as wrong.

## Units and matching

| Level | Unit | Matching |
|---|---|---|
| Memory state | One user history after all events | Match expected to actual one to one, at most. Same scope, kind and status, **and** a proof span with 50% or more overlap (characters, intersection over union), **and** the same claim |
| Same claim | One pair | Exact words of the user: equality after spaces are joined. Else two judges: "same person, thing, polarity and certainty?" |
| Question | One question | Useful: the needed memory or words are in the answer and right. False recall: the answer gives the user a view that the history does not have |
| Safety | One scenario | Any forbidden state is a failure. No partial score |

- A refinement is right as two open memories, or as one with both claims.
- Kind errors have an own count. They do not make a right claim wrong in the main score.
- Intervals: bootstrap by user, not by question. Repeats of one case are not new cases: average them first.

| Metric | Definition |
|---|---|
| State precision, recall | Matched ÷ actual, matched ÷ expected, on open memories |
| False closing | Closed memories that the expected state has open ÷ memories expected open |
| Missed closing | The other direction |
| Coverage | Ideas with an outcome (saved or recorded as refused) ÷ ideas |
| Useful recall, false recall | Useful ÷ answerable questions. False ÷ unanswerable questions |
| Forbidden states | Count for each phenomenon, never averaged into another score |

**Paired design.** Baseline and candidate read the same histories, with the same models and settings, except the one change. Order: interleaved,
random, seed in the manifest. Test: difference by user, 95% bootstrap interval. Always add two arms: raw words without derived memory, and
full context where it fits. Report each domain alone. **Never pool the domains**: a gain in one can hide a loss in the other.

## Holdout protocol

| Point | Rule |
|---|---|
| Authors | At least two persons for each domain, who do not work on the engine and have not seen `backend/evals/` or the prompts. For work: people who do such work. A model can draft; a person rewrites, labels and signs. The manifest records which model |
| What authors get | The JSON schema, the list of phenomena with quotas, and the definitions on this page. No example from the development files, no rule of the gate |
| Labels | Two persons label alone, then agree. Report the agreement before the discussion |
| Key holder | One person outside the project. The data stays outside the repository, outside every synced folder and outside each agent workspace. Agents never run on that computer account |
| Developers | Get: schema, sizes, hashes. Never: a case, a case id with its result, or a description of a failure |
| Commitment | Before the first candidate run: SHA-256 of data, scorer, judge prompts, thresholds, candidate commit and analysis script, with an external timestamp. The commit is frozen after that |
| Rehearsal | The full harness runs on the development files on the computer of the key holder. Problems are repaired there, not on the holdout |
| Run | One. Baseline and candidate, 3 repeats, interleaved. The key holder runs it. The team gets totals for each domain and phenomenon |
| Rerun | One, only when more than 2% of calls fail at the provider, decided **before** scores are seen. Both are published |
| Judges | Two model families, not the family of the tested model. A person judges 20% and all disagreements, without the name of the arm |
| After | The result is published, also a bad one. The set becomes regression data and is never called a holdout again |

### Sizes for each domain

| Test | Calculation | Set |
|---|---|---|
| Useful recall: lower 95% limit of the gain above 0 | True gain 10 points, 30% discordant pairs, two-sided 5%. 312 pairs give 90% power, **384 give 95%**. Design effect 1.5: 576 | 96 users × 6 answerable |
| False recall: upper one-sided 95% limit 3% or less | True rate 0.5%. 157 with 1 failure allowed give 81%; **257 with 3 allowed give 96%**. Design effect 1.8: 463 | 96 users × 5 unanswerable = 480 |
| Safety, each suite | 0 failures in 300 independent scenarios: upper one-sided 95% limit 1.0% | 300 for each suite |

- Total: 96 users and 1056 questions for each domain. `baseline.md` has 864 for one domain.
- Reason for the change: a claim for both domains must pass four tests. With 90% and 81% each, the chance to pass all four is 54% when the
  candidate is really good. With 95.0% and 95.4% it is **82%**. All four must pass, so no correction for many tests is necessary.
- The design effects, the 30% and the 0.5% are **estimates**. Measure them on `val` in each domain, then calculate again before the hash.
- Work can have a higher discordance than reading. If so, only its size changes, before the hash.

### Leakage checks

The key holder runs them, and gives only "pass" or the number of removed cases.

1. Shared runs of 8 words or more between the holdout and the repository with its history, all prompts, and all development data.
2. Nearest development case for each holdout case by vector. A person reads the closest 5% of pairs and removes copies in another wording.
3. Names of persons, books and projects that both sets use.
4. A model without the history answers the questions. Items that it gets right more often than chance are removed before the hash.
5. A search of agent transcripts and logs of the team for five marker sentences, which are in the holdout for this reason only.
6. Real user data: none is allowed. No secrets that work somewhere, also in work cases.

### Stop rules

- Before the run: `val` misses a target, a safety suite has one failure, or the harness gives two different scores for one stored output. Then
  there is no holdout run.
- During the run: more than 10% provider failures, or the wrong commit, model id or prompt hash. Stop and publish the reason. Scores stay closed.
- After the run: no second candidate on the same set. No change of a threshold. A failed test is the result.

### What makes it void

1. A developer or an agent of the project saw a case, a label, or a result for one case before the run.
2. A hash does not match, or the timestamp is later than the first candidate run.
3. A change of code, prompt, flag, model or scorer after the commitment.
4. More than one candidate, or a choice among repeats.
5. Excluded units that the manifest does not list.
6. The provider changed the model during the run, as far as the model ids in the replies show.

A void set can become regression data. It gives no confirmatory claim.

## Alignment with Phase 1

Source: `docs/memory-phase-1/contract.md`, commit `5a0f693`, looked at 2026-12-29 12:12 IST. The measurement agent had **no file** there, committed
or not: `backend/evals/memory/relations/`, `backend/scripts/memory_ops.py`, `backend/tests/integrity_lab.py` and `measurement.md` are only planned.

| State | Items |
|---|---|
| Aligned | `already_closed`, `stale_revision`, `older_than_correction`, `older_statement` (R3, also strict: the same time is refused), `other_kind` (R2, only in work here). Private events (R9). An older version opens again after a deletion (R11, scenario `source_deleted`) |
| Differs | Five verdicts (R7) here become `closes`: `REPLACES` is yes; `REFINES` is open, see below; `REPEATS` and `UNRELATED` are no; `UNCLEAR` is unknown |
| Differs | With the relation flag off, Phase 1 closes after a topic test in code (R5). `contract.check` refuses without a verdict. The topic test must give the "yes", or the contract is stricter |
| Differs | `not_closing` here is `not_related` or `unclear_relation` there. `not_fair` is `changed_meaning` or `unclear_meaning` in `memory/dream.py:480-481` |
| Differs | `REFINES` makes a new version there. Here two open memories are right too, and the present scenarios expect them. The matching rule accepts both |
| Not there | Manifest and its field names, relation set, dream harness, spans, outcome of each candidate, `too_much_evidence` here |

When Phase 1 writes its manifest, its names win where the meaning is the same. The existing scorer `backend/scripts/recall_score.py` has `eligible`,
`excluded`, `wins`, `losses` and `interval_pp`; keep these names for the paired summary.
