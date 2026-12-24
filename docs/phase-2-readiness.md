# Phase 2 readiness

Phase 2 is the memory system. Nothing of it is built. This page says what it can use.

## Ready

| Part | State |
| --- | --- |
| Evidence | 12 event types with an author, a schema version, a book, a passage and a session |
| Claims of the model are apart from acts of the reader | `author` is fixed by the database |
| Statements in the reader's own words | REFLECTION_RECORDED and PREFERENCE_STATED |
| Origin of an answer | EXPLANATION_GENERATED stores the prompt version, the model and the citations |
| Consent and test data | `history_consent_at` and `is_synthetic` on the profile |
| Isolation | Row level security. A new table needs its own policies |
| Cost control | `model_calls` with daily limits |

## Not ready

| Gap | Why it matters |
| --- | --- |
| **No genuine history.** 0 agreeing readers, 0 complete sessions | A memory system cannot be judged on synthetic sessions |
| No background work | Consolidation runs outside a request. The project needs a scheduled job |
| Deleted events | A memory must disappear, or be checked again, when its evidence is deleted. Phase 2 must decide this first |
| No language review | Memories made from wrong Kannada answers would repeat the mistakes |
| Licence of Serene | It has no licence. To copy code from it, the owner must add one or agree in writing |
| Hackathon rules | Not known |

## Advice

Do not start Phase 2 before some agreeing readers have finished real sessions. Begin with the
question of deletion, then with one reader and one book.

**Verdict:** the technical base is ready. The data is not.
