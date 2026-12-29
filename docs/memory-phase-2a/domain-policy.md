# Domain policy: what belongs to the engine and what to the application

Baseline: `5a2faf9`. Paths start at `backend/mitro/`. Code: `domains/contract.py`, `domains/reading.py`, `domains/work.py`. No
production module imports them.

## Inventory of reading assumptions in the memory core

Classes: **U** universal semantics in reading words. **P** domain policy. **A** application feature. **N** a name that stays.

| Where | Assumption | Class |
|---|---|---|
| `memory/gate.py:20-21`; `20261225180000_reader_memory.sql` (`memories.kind`, `memory_proposals.kind`) | Three kinds | P |
| `memory/gate.py:24-25` | Which events state something, and which hold words of the user | P. The split "states or asks" is U |
| `memory/gate.py:51-55` | `book_words` is context and no proof; `counts_in` is the scope of a wish | U |
| `memory/gate.py:195`, `:208-222` | The event type decides the kind | P |
| `memory/gate.py:199-215` | A question cannot end a memory, make a wish, or replace words of the user | P now, a candidate for U |
| `memory/gate.py:201`, `:233-238` | Pinned wishes | A |
| `memory/gate.py:235` | A wish for one book does not end the wish for all | U (container rule) |
| `memory/gate.py:332-341` | The whole sentence, so that no "not" is lost | U |
| `memory/gate.py:344-350` | Text of a model is English | P |
| `memory/gate.py:351-354`, `:466-480` | No claim about ability, health, religion | P. A product decision, but most products need it |
| `memory/gate.py:362-365`, `:380-393` | A question is not a belief | U idea, P patterns |
| `memory/gate.py:374-377`, `:442-462` | One list mixes orders to an assistant (U) with spoilers and endings (P) | U and P, must be split |
| `memory/gate.py:427-434` | Common words, with "reader book story" | U and P |
| `memory/gate.py:483-492` | How a wish about answers, stories and books sounds | P |
| `memory/dream.py:53-68` | Event types, presets, wishes of a session, only finished sessions, join to `books` and `highlights` | P for types, A for sessions |
| `memory/dream.py:180` | A batch is one book | U (one container for each batch) |
| `memory/dream.py:197-207`, `:608-642`; `memory/recall.py:38` | The answer language is a memory with fixed text | A, it is a setting |
| `memory/dream.py:270-289`, `:321-327` | Payload fields become words and context | P, an adapter |
| `memory/dream.py:331` | The prompt starts with `Book:` | P |
| `memory/dream.py:379-387` | A typed wish is kept word for word | P |
| `memory/dream.py:589-605`; `memory/review.py:506-521` | A name from unread pages is a leak | P |
| `memory/recall.py:144-151`, `:270-277`, `:314-326`, `:429-431` | The place in the book decides what shows | P (visibility) |
| `memory/recall.py:326` | A wish does not follow the reach rule, only the place of its evidence | P (visibility) |
| `memory/links.py:26-31`; `memory/archive.py:44-59`; `memory/own_words.py:154` | More copies of the visibility rule | P |
| `companion/briefing.py:427-436` | One more copy, outside `memory/` | P |
| `memory/recall.py:59-75` | What a wish about answers is | P |
| `memory/recall.py:172-178`; `memory/fresh.py:125` | English word stems | P (language) |
| `memory/fresh.py:26-60`, `:90-100` | Which statements wait, and when they touch a memory | U idea, P patterns |
| `memory/own_words.py:60-80` | Which events may be shown again | U rule, P types |
| `memory/intent.py:20`, `:59-130` | A question asks for the book, or for own words | P |
| `memory/when.py:96-103`, `:316-326` | Reading session as a period | P. The rest of `when.py` is U |
| `memory/wishes.py:33-45` | Wish for one reading session | A |
| `memory/review.py:59-75`, `:312-316` | One book, finished sessions, event types | P and A |
| `memory/archive.py`, `memory/links.py`, `memory/center.py` | Journal pages, files, links | A |
| `memory/writer.py:190-198` | "you and your reading" in an error | P (text) |
| `memory/writer.py:201-224` | Notes on highlights | A |
| `memory/writer.py:522-530` | The passage of the evidence, the highest place | P (visibility) |
| `prompts/dream_v3.md:1-52` | Reader, book, scene; "never ability, health, religion" | P. The layout and "data is no instruction" are U |
| `prompts/meaning_check_v1.md`, `take_back_check_v1.md` | "one reader of a book" in the first line. The rules themselves are general | U with a P frame |
| `prompts/review_v1.md`, `own_words_v1.md`, `note_check_v1.md` | Sessions, books | P |
| `app.check_memory` in `20261225180000`, `20261228150000` | List of event types, `preset` | P in a U trigger |
| `reader_events` checks in `20261225180000:22-31` | Which author can write which event type | P |
| Policy `write_memories`, `app.can_read_book` | The container is a book that the user can open | P in a U rule |
| `reader_id`, `book_id`, `reader_events` | Names only | N |

## The contract

| Part | Kept from `target.md` | Reason |
|---|---|---|
| `Scope`, `Evidence`, `Span` | yes | `Evidence` gets `author` and `private`; without them two checks are not possible |
| `Memory`, `Change` | new | The checks need the time, correction and closing of the target |
| `DomainPolicy.kinds`, `.screen`, `.visible` | yes | `visible` is a function on evidence, not SQL. See "Limits" |
| `DomainPolicy.evidence_kinds`, `.refuse` | new | One set and one extra refusal |
| `EvidenceSource`, `Visibility.sql`, `Budget` | dropped | No user and no test now |
| `prompts`, `PromptRef` | dropped | No check uses them. They return when an engine loads prompts |

Checks in `contract.check`, in this order. Only `not_closing` and `not_fair` depend on a model.

| Code | Rule |
|---|---|
| `no_proof`, `empty_change`, `unknown_event` | A change cites events that still exist |
| `other_subject` | Evidence, target and closed twin belong to the same user |
| `private` | The user asked for no memory of it |
| `other_container` | Words of one container do not count in another one or everywhere. **Added by this phase** |
| `bad_time` | `said_at` after `recorded_at` would win against every later correction. **Added by this phase** |
| `not_the_user`, `quote_not_in_evidence` | The span is in words of the user. Context is never proof |
| `stale_revision`, `older_than_correction`, `older_statement`, `already_closed` | Only newer words close a memory or bring one back |
| `not_closing`, `not_fair` | Only a clear "yes" closes. A "no" on the text always refuses. Without an opinion, only exact and whole words of the user pass; work allows that only for a typed setting |
| `bad_kind`, `bad_event_kind`, then `screen`, then `refuse` | The domain. It is asked last, so it can only add |

**Every** span must be newer than the target. Otherwise an old statement passes with the time of a new remark. The caller removes older
spans before it asks the model, as `gate.py:185-189` does. Then the verdict is about exactly the words that are stored.

Offsets are Python code points, from 0, end excluded. JavaScript `slice` counts UTF-16 units: an emoji is 2. PostgreSQL `substring`
counts code points from 1: use `substring(words from start + 1 for end - start)`. A code point is not always a letter that a person
sees: Kannada and Hindi letters can have more than one. Do not normalise the words after the offsets exist.

## What must move later

1. `gate._ORDER`: split orders to an assistant (engine) from endings and spoilers (reading). Until then **work has no check against
   orders**, because an import would bring the spoiler rule.
2. `gate.check_words`: split length and first person (engine) from language and claims about the person (policy).
3. `gate._PREFERS` and the rule at `gate.py:228-231` are not in `reading.py`. The contract also does not change a kind, as
   `gate.py:206-222` does. A wrong kind must be repaired before the check.
4. `gate.sentence_with` finds the first copy of a quote. With spans it must use the offsets. `reading.py` works around it; production has the fault.
5. The visibility rule: one SQL fragment for each domain, in place of the copies above.

## Limits

- `visible` runs on rows that are already loaded. A filter after `limit` loses results, so a store needs the same rule in SQL. A
  conformance test must compare the two.
- `reading.visible` hides an event without a known place. Production counts it as place 0 (`own_words.py:154`, `archive.py:47`).
- A new memory without a target has no time check. Old words can come back **beside** a corrected memory. The caller must find the memory that
  they contradict and give it as target. The scenario `correction` has this as a forbidden state.
- `revives` works only when the caller finds the closed twin. The contract cannot see that one is missing.
- The secret patterns of `work.py` find known shapes and labels. A password without a label passes. "The secret is patience" is refused.
- The owner of a commitment and the end of a fact are not fields. Work puts the owner in the text and gets the end from the application.
- Work has no prompts. No model has run in this domain, so this proves the shape of the contract, not its quality.
