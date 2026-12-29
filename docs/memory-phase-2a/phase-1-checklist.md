# Phase 1 compatibility and integration checklist

Phase 1 is not complete. Its state here is `docs/memory-phase-1/contract.md` at `5a0f693`, 2026-12-29. **Read the final version before any step.**
No code of Phase 2A depends on it.

## Interfaces that need reconciliation

| # | Interface here | Phase 1 | Work | Who decides |
|---|---|---|---|---|
| I1 | `Reply.finish` | 1D records cut replies. `SarvamClient.chat` returns only text at the baseline | Use the same words: `complete`, `cut`, `refused`, `other`. Check `finish` before `gate.parse` | Phase 1 owner |
| I2 | `Calls`, `Attempt`, `Cost` | `CallLog`, table `model_calls` | One mapping. The table has no provider, currency, `cancelled` or finish reason, and stores an unknown cost as 0. Needs a migration, or a refusal of unknown cost | Owner: what does the budget hold for an unknown cost? |
| I3 | `ProviderError.code` | Runs store codes such as `chat_unavailable`; R8 fails the run | Map to the stored names. Do not rename stored codes | Phase 2B |
| I4 | Retries in the adapter | Bounded retries of runs | Retries multiply: 2 tries for each call × tries for each run. Set one total limit | Phase 1 owner |
| I5 | `Change.closes` yes, no, unknown | R7: `REPLACES`, `REFINES`, `REPEATS`, `UNRELATED`, `UNCLEAR` | `REPLACES` = yes; `REPEATS`, `UNRELATED` = no; `UNCLEAR` = unknown. **`REFINES` is open:** R7 makes a new version, so probably yes; the scenarios accept two open memories too | Phase 1 owner |
| I6 | `closes` is always necessary | R5: with the flag off, a topic test in code decides | The same topic is not the same as "closes". Either the flag is on when the engine uses this contract, or the contract gets this path by an explicit decision | Owner |
| I7 | `Memory.said_at`, `corrected_at`, `closed_at` | `gate.Memory.said_at`, `.closed_by`, `.closed_said_at` | `closed_at` = `closed_said_at` for a run, `updated_at` for the reader or NULL (R4) | Phase 2B |
| I8 | Every span must be newer than the target | `gate` drops older statements first | Compare after Phase 1B is final | Phase 2B |
| I9 | `Span` with code points | Not there yet; the primary agent adds quote positions | Same unit, start at 0, end excluded. Test with an emoji and with Kannada | Phase 1 owner |
| I10 | Rules `other_container`, `bad_time` | No equal rule | Accept as universal, or move to a domain | Owner |
| I11 | `other_kind` only in work | R2 for wishes | Add R2 to `reading.py`, or make it universal | Phase 2B |
| I12 | Private evidence is refused | R9, in the database | Aligned. Keep both | - |
| I13 | Deletion rules S14 to S17 in [storage.md](storage.md) | R10 to R13 | Aligned in the text. Compare with the final migrations | Phase 2B |
| I14 | `reading.py` imports `gate` | Phase 1 changes `gate.py` | `test_domains.py` compares both and must run after the merge. A failure there is information, not a reason to change `gate.py` | Phase 2B |
| I15 | Space id for each vector | Migrations `20261229120000` to `2026122914…` | New side tables start from the final `check_memory` and `clear_source_vectors`. See [embedding-providers.md](embedding-providers.md), section 4 | Phase 2B |
| I16 | `closed_event_ids` | New column; `clear_source_vectors` does not read it | Decide if the words that closed a forgotten memory lose their vector | Owner |
| I17 | Calibration records | 0.935 in `gate.py` | If Phase 1 changes it, change `sarvam_embedding.MEASURED`. A test finds it | Phase 2B |
| I18 | Result manifest in [evaluation.md](evaluation.md) | The measurement agent has no file yet | Its names win where the meaning is equal | Phase 1 owner |
| I19 | Unknown place of evidence: `reading.py` hides it | Production counts it as place 0, so it shows | Decide which is right. Hidden is safer against spoilers | Owner |

## Order of integration (Phase 2B, after the Phase 1 merge)

- [ ] Phase 1 is complete, reviewed and merged. The compromised Supabase key is off.
- [ ] Rebase this branch. Run `tests/phase2a`, then the full backend suite.
- [ ] Close I1 to I19, each with a decision or a test.
- [ ] Compare recorded requests: the Sarvam adapter must send the same bytes as `SarvamClient` for each memory call.
- [ ] Put `ChatModel` behind the memory calls only. Speech, translation and answers do not change.
- [ ] Split `gate._ORDER` and `gate.check_words` into engine and reading parts, with no change of results.
- [ ] Add the space id **before** any second embedding model.
- [ ] Live contract test for each provider, with synthetic text, an approved key and an approved cost limit.
- [ ] Production keeps one configured provider. A second provider gets private text only after the owner approves it and the privacy text says so.

## Conflicts between files

None expected: this branch adds files and changes none. New folders: `backend/mitro/providers`, `backend/mitro/domains`,
`backend/tests/phase2a`, `backend/evals/phase2a`, `docs/memory-phase-2a`.
