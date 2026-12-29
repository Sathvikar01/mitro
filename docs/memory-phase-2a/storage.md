# Storage interface: proposal

No implementation and no migration. PostgreSQL stays the only store. The interface is mostly a list of rules that a store must prove. A
second store is allowed only when it passes all of them.

## Sketch

```python
class MemoryStore(Protocol):
    async def claim(self, scope: Scope, work: str, *, lease: timedelta) -> Run | None: ...
    async def pending(self, run: Run, limit: int) -> list[Evidence]: ...
    async def commit(self, run: Run, changes: Sequence[Accepted], read: Sequence[Handled]) -> Result: ...
    async def search(self, query: Query) -> list[Candidate]: ...
    async def correct(self, subject: UUID, memory: UUID, words: str, key: str) -> UUID: ...
    async def forget(self, subject: UUID, memory: UUID) -> None: ...
    async def delete_event(self, subject: UUID, event: UUID) -> None: ...
```

- `Accepted` is a `Change` that passed `contract.check`, with its vector. `Handled` is an event with its outcome for each idea.
- `Run` has an id and an end of the lease. It is the only right to commit.
- `Candidate` has a reason (words, vector, pin, time) and the evidence that visibility needs.
- `delete_event` is new against `target.md`: deletion is the rule with the most ways to fail.
- Keep, stop, restore, widen, pin and link stay in `writer.py` and `links.py`. They are application features.
- No generic repository. SQL inside the memory modules stays there.

## Conformance rules

"Today" is the baseline `5a2faf9`. Phase 1 plans changes for the rows with (P1), from its contract at `5a0f693`.

| # | Rule | Today | Test idea |
|---|---|---|---|
| S1 | Text, scope and kind of a version never change. Evidence can only shrink | yes, trigger | Update each column |
| S2 | Evidence belongs to the same subject | yes, trigger | Insert with an event of another user |
| S3 | A private event is never evidence, support, a closing statement or an indexed source | **no** in the database (V7) (P1 R9) | Insert as owner role and as writer role |
| S4 | Evidence is an event of the user, of an allowed kind | yes, trigger with a fixed list | Insert with a model event |
| S5 | A stored span equals the words at its offsets, and goes with its event | **no** spans yet | Emoji and Kannada before the quote; delete the event |
| S6 | One successor for each version | yes, unique `supersedes_id` | Two commits for one target |
| S7 | A run without a valid lease commits nothing | yes, status under a lock (`dream.py:493-501`) | Let the lease end, start a second run, commit the first |
| S8 | Changes, outcomes and read marks are one transaction | yes (`dream.py:485-582`) | Fail after each statement |
| S9 | Each idea of an event has an outcome, also when it is over a limit | **no** (V5) | Ten ideas in one note |
| S10 | The same batch two times gives one result | yes, by the read mark | Commit again with the same run |
| S11 | The same correction key gives the same memory. Other words with that key are refused | yes (`writer.py:150-161`) | Repeat and change |
| S12 | The time rules hold at commit, not only at the proposal | in part (P1 R3, R4) | Correct the target between proposal and commit |
| S13 | Who closed a memory, and with which words, is stored with the closing | **no** (P1, new columns) | Close by run and by user |
| S14 | Deletion of an event removes each text and vector made from it | yes, with gaps (V6) | Search all tables and indexes for a marker word |
| S15 | After a deletion, an older version closed only by the deleted words is in use again | **no** (V6) (P1 R11) | Scenario `source_deleted` |
| S16 | Nothing brings back what the user forgot, stopped or corrected | yes by read marks; **not safe** with a second reading | Forget, then read all events again |
| S17 | Evidence is never cut in silence | **no**, 40 at most (`writer.py:91`) (P1 R13) | 41 sources |
| S18 | A vector has a space id. Two spaces are never compared. It can be rebuilt | **no** | Two models with the same size |
| S19 | Search obeys visibility before its limit | yes, in copies | Many hidden rows that rank higher |
| S20 | No user can read or write rows of another one, also when the application forgets a filter | yes, RLS | Query without a filter on the subject |
| S21 | A log or an error holds no words of the user | yes, codes only (`dream.py:143`, `center.py:46`) | Marker word in a failing commit |

## Transactions, leases, idempotency

1. `claim`: short transaction. Lock the subject, end old leases, select events of **one** container, insert the run.
2. Model calls: no transaction and no lock is open.
3. `commit`: lock the subject, lock the run, check the lease, read each target again, run `contract.check` with the present state, write.
   The verdicts of the model are for the text and target that were shown. If the target changed, the verdict is not valid: `stale_revision`.
4. A failure writes the outcome of the run and nothing else. The events stay unread.
5. The lease is longer than the longest run, or the run extends it. An ended lease is not an error for the user.
6. Order of locks: subject, then run, then memories. A deletion takes the same subject lock. Today the row lock on the evidence
   (`for key share` in `app.check_memory`) covers this race.

Keys: a correction has a key from the client. A commit has the run id. A read mark has the event id **and**, for a second reading with a
new prompt, the prompt id. A second reading must need a mark of what the user forgot (S16) before it is allowed.

## Deletion and reconstruction

| Data | On deletion of an event |
|---|---|
| Event, span, vector of its words | Deleted |
| Memory with this event as proof | Deleted, also when it has other proof. Its text can hold the deleted words |
| Memory with this event only as support | Stays. The support goes, and `said_at` is computed again |
| Older version that only these words closed | In use again, if the user did not close it (S15, S16) |
| Other events of a deleted memory | Read again, if the user did not forget, stop or correct it |
| Pins, links, suggestions, notes of answers | Deleted with the memory |
| Outcome of the run | Keeps codes and counts, no words |

Vectors are derived data: a store can drop and rebuild them. Memories are not: a model can give another text the second time.
"Reconstruction" is therefore a reading of remaining events under the same checks, not a replay. Backups and logs of providers are outside
this contract; the privacy text must say how long they live.

## Interface or PostgreSQL

| Rule | Place | Reason |
|---|---|---|
| Spans, time, scope, verdicts | `contract.check`, called by the engine and again in `commit` | One rule for all stores, fast tests |
| S1 to S4, S13 | Trigger and column checks | They hold for a second writer, a script or a mistake |
| S14 to S16 | Trigger on deletion | A deletion can come from a cascade or from SQL by hand |
| S20 | RLS and roles | The application can forget a filter |
| S6 to S8, S11 | Unique keys, row and advisory locks | A store with other means must pass the same race tests |
| S19 | SQL fragment from the domain, inside the query | See domain-policy.md, "Limits" |
| Allowed kinds and event types | A database check today. Later a table for each domain, or a check for each deployment | A second domain now needs a migration |

A store without triggers or row security must have one writer service that nobody can bypass, and the same tests must run against its raw
access path. This is a security decision for the owner, not an adapter detail.

## Open

- One database for each application, or a `domain` column? No present need decides it. One for each application is simpler and isolates better.
- S14 says "delete the memory even with other proof". Phase 1 keeps this (R10). The user can lose a current view when an old note goes.
