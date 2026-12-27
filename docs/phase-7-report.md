# Phase 7: results

The reasons are in the [audit](phase-7-audit.md). No prompt, model, migration or screen changed.

## What changed

| Proposal | Change | Where |
| --- | --- | --- |
| P1 | One request translates the question once. English words of the book are never translated | `Asked` in `ai/retrieval.py` |
| P2 | The route comes before the hold. The spoiler answer is free, also at the limit of the day | `ai/answers.py` |
| P3 | No read text: a fixed sentence in three languages. A search without a result uses the last pages | `ai/answers.py`, `ai/retrieval.py` |
| P4 | 75 s for a request. No paid call starts after that | `CallLog.ends_at`, `ai/sarvam.py` |
| P5 | An error in the wider search keeps the answer that passed its checks | `ai/answers.py` |
| P6 | Each refusal has its own code | `InvalidAnswer.code` |
| P7 | A call that Mitro stops is recorded as `stopped` | `ai/sarvam.py` |
| P8 | The answer event has a trace, and the log has one line for each question | `AnswerTrace` in `events.py` |

## Paid work for one question

Measured with the scripted model of the tests: the same questions on `main` and on this branch.

| Path | Chat calls | Translated characters | INR for translation |
| --- | --- | --- | --- |
| Question, no selection | 1 → 1 | 24 → 24 | 0.048 → 0.048 |
| Selection and a memory | 1 → 1 | 51 → 24 | 0.102 → 0.048 |
| The same, with the wider search | 2 → 2 | 75 → 24 | 0.150 → 0.048 |
| The same, 599 characters | 2 → 2 | 1298 → 599 | 2.596 → 1.198 |
| Request for the ending | 0 → 0 | 0 → 0 | 0 → 0 |
| No read text | 2 → 0 | 24 → 24 | 0.048 → 0.048 |

Before, the last path ended with an error. Now it ends with a sentence. The usual question
costs the same as before: this phase removes waste from the long paths, not from the short one.

## States of a question

```
saved ──> answered for free (spoiler)
  └─> money held ──> steps, 75 s ──> checked ──> saved with trace ──> settled
        │                 └─> refused or service error ──> settled, the same key can try again
        └─> limit reached: nothing is saved
```

## What was not checked

- The query for memories with a selection now has the original English words of the book in place of
  their machine translation. A comparison of the vectors with the real service was not possible: the
  development key has no credit. The words are the same text or closer to it, so the risk is low.
- A second request with the same key, while the first one runs, can still pay twice (W10).
- The 75 s limit is tested with a clock at zero and with the time for each call, not with a slow service.
- The two fixed sentences in Kannada and Hindi need a look from a native reader.
