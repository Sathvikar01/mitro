# Phase 1: shared contract

Base: `5a2faf9`. Keep this branch local until the owner allows a push. Only the primary agent changes this file and the parts under "Frozen".

## Rules of behaviour

| # | Rule |
|---|---|
| R1 | A run closes a memory only when the new words are about the same thing. Unrelated words become a memory of their own (UPDATE) or are refused (RETRACT) |
| R2 | A wish never closes another kind, and another kind never closes a wish by UPDATE |
| R3 | A run closes a memory only with statements newer than `said_at` of the target. `said_at` includes `memory_support` |
| R4 | A view that a run closed comes back with statements newer than `closed_said_at`. A view that the reader closed (`closed_by` is `reader` or NULL) needs statements newer than `updated_at`, as before |
| R5 | R1 to R4 hold in code with the relation flag off. With the flag off, R1 is a deterministic topic test on both texts. In doubt, do not close: keep both |
| R6 | With the flag on, a separate model question decides R1 after the code rules. It can only stop a closing, never allow one that code refuses: the question is not asked for these |
| R7 | Verdicts: `REPLACES` close and replace. `REFINES` new version. `REPEATS` one more source, no new version. `UNRELATED` a memory of its own; a retraction is refused. `UNCLEAR` or two verdicts: nothing closes |
| R8 | The relation service fails: the run fails, nothing is written, the events stay unread |
| R9 | A private event (`without_memory`) is never evidence, support, a closing statement, or the source of a checkpoint that names a memory. The database refuses it for every role |
| R10 | Deletion of an event deletes each memory that cites it, and every text and vector made from it. This is as before |
| R11 | After R10, what remains is rebuilt from remaining evidence only. An older version that only the deleted words closed is in use again. Remaining statements of a deleted memory in use are read again |
| R12 | R11 never brings back what the reader forgot, stopped or corrected. In doubt, leave it out |
| R13 | Evidence is never cut off in silence. A memory names all its sources, or the change is refused |

## Frozen (in the contract commit)

- Columns `memories.closed_by`, `closed_said_at`, `closed_event_ids` (`20261229120000_memory_closing.sql`). `writer._close` fills them; `writer.add(closing=...)`, `writer.apply`.
- `gate.Memory.said_at`, `.closed_by`, `.closed_said_at`, filled by `recall._STATED`.
- `Settings.memory_relation_check_enabled = False`; `prompts.RELATION_PROMPT`; fixtures `sarvam.relation`, `sarvam.relations`, `relation_check`.
- New reason codes: `older_statement` (R3), `other_kind` (R2), `not_related` (R1, refused retraction), `unclear_relation` (R7), `too_much_evidence` (R13).

## Owners

| Owner | Files |
|---|---|
| A | new files only: `backend/tests/test_integrity.py`, `backend/tests/integrity_lab.py`, `backend/evals/memory/relations/`, `backend/scripts/memory_ops.py`, `docs/memory-phase-1/measurement.md` |
| B | `backend/mitro/memory/{gate,dream,meaning,recall,fresh,review}.py`, `backend/mitro/prompts/relation_check_v1.md` (keep its first paragraph), `backend/tests/test_relations.py` |
| C | `supabase/**` (new migrations `20261229130000` to `20261229139999`, each with a rollback), `backend/mitro/memory/writer.py`, `backend/mitro/events.py`, `backend/mitro/reading/{history,highlights}.py`, `backend/tests/test_deletion.py`, `backend/tests/test_privacy_rules.py` |
| Primary | everything else, `conftest.py`, this file, migrations from `20261229140000` |

A need outside your files: do not edit. Report it with the exact change.

After the merge the primary agent adds quote positions, the state of each candidate, bounded retries and the end of the eight-proposal loss. Do not build these.

## Added after the merge

| # | Rule |
|---|---|
| R14 | Each new memory names the exact place of its quotes (`memory_spans`): characters from 0, end not included. The database compares the place with the event |
| R15 | A proposal is `accepted` (written), `rejected` or `deferred`. Proposals that nobody decided about are counted in `memory_waiting.unresolved` |
| R16 | An event gets a checkpoint only when all its proposals are decided. There is no limit of proposals in one batch |
| R17 | An event is tried 3 times at most when its words can cause the failure. A failure of the service counts no try. An exhausted event stays on record and never looks read |
| R18 | A retry reads the events again from the database, so deleted and private words cannot return with it |
| R19 | Only a statement that is itself about the target closes it (`Draft.closing`), and only its time counts for R3. A question, or another remark in the same proposal, gives no time and no authority. When the reader's words name something else, a shared word that only the model wrote does not count |
| R20 | A model's sentence can stand for the reader's words only when these are in another script or language, or name nothing ("It is a threat"). A name, a place ("near River Road") or "this street" names something. "The street near the lamp" is about the street. "I was wrong about X", when neither X nor the model's sentence has a word of the memory, is not decided by code: the take-back question must say BACK, also with the flag off |
| R21 | The checkpoint of each choice of the answer language names the memory of the last choice. So a deletion gives an older choice back, and "Forget", "Stop" and a correction end them all. It also settles the older unread choices of sessions that are still open. The same language chosen again after another one makes a new version |

## Quality

No existing test or expectation changes. Prompts have 100 lines at most. Follow the style of the code: short comments in simple words, line length 100, `ruff check`, `ruff format`. New code works with the old schema only where a migration can come later; the migration goes live first. No sealed dataset is opened: nothing with `sealed` or `held` in its name, and no `backend/evals/checks` case is copied.
