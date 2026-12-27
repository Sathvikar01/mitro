# Phase 7: results

The reasons are in the [audit](phase-7-audit.md). No prompt, model, migration or screen changed.

## What changed

| Proposal | Change | Where |
| --- | --- | --- |
| P1 | One request translates the question once. English words of the book are never translated | `Asked` in `ai/retrieval.py` |
| P2 | The route comes before the hold. The spoiler answer is free, also at the limit of the day | `ai/answers.py` |
| P3 | No read text: a fixed sentence in three languages. A search without a result uses the last pages | `ai/answers.py`, `ai/retrieval.py` |
| P4 | 75 s for a request. No paid call starts or runs after that | `CallLog.ends_at`, `ai/sarvam.py` |
| P5 | An error in the wider search keeps the answer that passed its checks | `ai/answers.py` |
| P6 | Each refusal has its own code | `InvalidAnswer.code` |
| P7 | A call that Mitro stops is recorded as `stopped` | `ai/sarvam.py` |
| P8 | The answer event has a trace, and the log has one line for each new question that passes the limits | `AnswerTrace` in `events.py` |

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
  └─> money held ──> steps, 75 s ──> checked ──> settled ──> saved with trace
        │                 └─> refused or service error ──> settled, the same key can try again
        └─> limit reached: nothing is saved
```

## Independent review

Another model read both changes without the opinion of the author. It found nine problems, and each
one was real. The new tests fail on the code before the corrections.

| Problem | Correction |
| --- | --- |
| A reply in small parts could pass the 75 s limit | One limit for the full call. No wait that ends too late |
| The hold of 0.20 INR was less than the longest path | 0.40 INR. The longest path was calculated as about 0.36 |
| A slow translation could be billed two times | It is not repeated after a timeout |
| An unopened book could show its first passage to the model | The limit is 0 until the book is opened |
| Sixty headings could hide the read text | The last pages are the last passages with text |
| A vector reply with a wrong shape lost a checked answer | Each vector is checked. A bad one is a service error |
| A new try after more reading gave an error 409 | It keeps the place of the first try |
| An error code of the service could bring reader text to the log | Only a name such as `invalid_api_key_error` passes |
| The trace named steps that did not start, and a ready answer showed a wish | Both are corrected |

The hosted tests then showed a fault of Phase 6.3. The state of a briefing scene was read with two
queries. A claim of another tab between them gave a short briefing, without a second payment. One
query reads it now, and a test puts the claim at that moment.

## What was not checked

- The query for memories with a selection now has the original English words of the book in place of
  their machine translation. A comparison of the vectors with the real service was not possible: the
  development key has no credit. The words are the same text or closer to it, so the risk is low.
- A second request with the same key, while the first one runs, can still pay twice (W10).
- The 75 s limit is tested with a clock at zero, with the time for each call, and with
  a local server that sends its reply in small parts. The real service was not made slow.
- The two fixed sentences in Kannada and Hindi need a look from a native reader.
- The hold is a calculation from the usual sizes, not a limit for each call. A path with much longer
  Kannada or Hindi text, or a call that the service bills after a timeout, can cost more. The real
  cost of each finished call always counts for the day.
- The database has no part in the 75 s limit. No paid call can start after it, so the hold of 180 s
  is still long enough.
- `/history` returns the trace of an answer to its own reader. It has only ids and names of steps.
