# Memory phase 1: measurement

Baseline: commit `5a0f693`, all flags at their defaults. The first part is the result, scripted and
live. The later parts describe the baseline before the fixes, and how to measure. A scripted result
shows what the code does with a given proposal. It says nothing about how good the model is.

## Result

43 histories, data and model settings equal in all columns. "Off" and "on" are the relation flag.
The live model is `sarvam-105b-conversations`, temperature 0.2.

| | Scripted, baseline | Scripted, new | Live, baseline | Live, off, 1 | Live, off, 2 | Live, off, 3 | Live, on |
|---|---|---|---|---|---|---|---|
| Commit | `5a0f693` | `f38400e` | `5a0f693` | `abfe68b` | `c5fa54b` | `b7ba4f8` | `abfe68b` |
| False closings | 9/54 | 0/45 | 8/35 | 0/31 | 0/30 | 0/28 | 0/31 |
| Lost with no record | 1/181 | 0/181 | 1/181 | 0/181 | 0/181 | 0/181 | 0/181 |
| Rebuilt after a deletion | 0/2 | 2/2 | 0/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| Recall of memories | 62/75 | 75/75 | 60/75 | 69/75 | 68/75 | 65/75 | 66/75 |
| Missed changes | 7/69 | 0/75 | 24/86 | 21/91 | 22/92 | 22/87 | 22/89 |
| Order in time | 10/16 | 16/16 | 5/16 | 5/16 | 3/16 | 5/16 | 3/16 |
| State all correct | 33/43 | 43/43 | 18/43 | 22/43 | 20/43 | 22/43 | 22/43 |
| Cost in rupees | 0 | 0 | 0.54 | 0.50 | 0.49 | 0.51 | 0.65 |

- The code no longer closes wrong memories or loses statements in these histories.
- The live model still misses about one change in four, as before. It often proposes ADD where the
  rule in `dream_v3` asks for UPDATE. Then both views stay. No fix of this phase changes that.
- The relation flag gave no benefit for 30 % more cost, so it stays off.

**The relation question alone** (366 pairs, live, 46 calls, ₹0.45, median 680 ms, longest 1.8 s): 301
exact, but 48 of 151 pairs that must stay open were closed, and 0 of 152 changes were lost.

**"I was wrong about X"**, when no word names the memory: 7 unrelated and 5 related pairs, each asked
twice. The take-back question closed 6 of 14 unrelated and all 10 related ones. The relation
question closed 5 of 14 and 10 of 10. So neither is a safe judge. The case needs a wrong target from
the model and these exact words of the reader. The older view then stays in History.

**When the provider fails**: without `--pace`, Sarvam refused calls (HTTP 429, about 60 calls a
minute). About a quarter of the runs failed. None left a half-written memory, and the statements
stayed unread. A reply cut at the token limit has `finish_reason` "length", also live.

## Baseline outcome of each defect

`backend/tests/test_integrity.py`: 36 cases failed at the baseline, each for the reason below. They had
a strict `xfail` then. All pass now, and the marks are gone.

| Defect | Outcome at the baseline | Test |
|---|---|---|
| F1 | Words about something else close the memory, also a corrected one | `test_words_about_something_else_close_no_memory` |
| F2 | A wish closes a thought, and a thought closes a wish | `test_a_wish_closes_no_memory_of_another_kind`, `test_a_thought_closes_no_wish` |
| F3 | Words about something else take a wish back | `test_a_wish_is_not_taken_back_with_words_about_something_else` |
| F4/V4 | Older words of an open session replace the newer view | `test_older_words_of_an_open_session_do_not_replace_a_newer_view` |
| F5/V3 | In one session of 25 statements, the view that returned stays closed | `test_a_view_that_returns_in_one_long_session_is_the_view_in_use` |
| F4/F5 | The result depends on the order of reading | `test_the_order_of_reading_does_not_change_the_result`, `test_any_order_of_arrival_gives_the_state_in_time_order` |
| F8/V5 | 12 ideas: 8 kept. The other 4 are refused, their events get a checkpoint and are not read again | `test_twelve_ideas_in_one_batch_are_not_lost` |
| Cut reply | 2 of 3 statements get a checkpoint, but no memory | `test_a_cut_reply_loses_no_statement` |
| Stale target | When the target is stopped or deleted, the statement gets a checkpoint, but no memory | `test_a_target_that_changes_during_the_run_loses_no_statement` |
| Cap of 40 | A change of a memory with 40 sources cuts sources off | `test_a_change_of_a_memory_with_40_sources_cuts_none_off` |
| F9, F10/V6 | After a deletion no memory is left, and the closed row still names the deleted event | `test_after_a_deletion_the_other_words_still_count`, `test_nothing_made_from_deleted_words_is_left[newest]` |
| F10, corrected | The reader's correction does not come back | `test_a_correction_is_in_use_again_when_the_words_that_closed_it_go` |
| F11 | The old view stays in use beside the new one | `test_a_change_to_a_view_that_is_in_use_closes_the_old_view` |
| F12 | A memory for every book becomes a memory for one book | `test_words_in_one_book_do_not_narrow_a_memory_for_every_book` |
| F18 | The old and the new text of a note both become memories | `test_only_the_last_text_of_an_edited_note_is_read` |
| S3/V7 | The database accepts a private event in 4 places, for both roles | `test_the_database_refuses_a_private_event_behind_a_memory` |

The other 25 cases pass at the baseline and must stay green: true changes, true retractions,
repeats, retries, other readers, memories that the reader closed, and the instruments themselves.

## How to run

In `backend`, with `TEST_DATABASE_URL` for a PostgreSQL server on this computer:

    uv run pytest -q -n 4 tests/test_integrity.py
    uv run pytest -q -n 4 tests/test_authority.py
    uv run python -m scripts.memory_ops run --out OUT.json        # 43 histories, about a minute
    uv run python -m scripts.memory_ops run --out OUT.json --confused --orders 4
    uv run python -m scripts.memory_ops show OUT.json --expect scripted
    uv run python -m scripts.memory_ops run --live --max-inr 3 --pace 2.8 --out OUT.json   # about ₹0.5
    uv run python -m scripts.memory_ops relations                 # checks the relation set
    uv run python -m scripts.memory_ops closings-sql              # prints a read-only query

`run` makes a database `ops_*` and drops it at the end. A run that is killed leaves it behind.
The query of `closings-sql` counts suspicious past closings. The owner runs it; the script does not.

Live mode pays for calls. It needs `--live` and `--max-inr`, and stops at that limit. Use
`--pace` (seconds between two dreams), because the service allows about 60 calls a minute.

## Baseline numbers

Commit `e345ab2` (the code of the baseline plus these tests), clean tree, 43 histories, 0 failures.
"Confused" is a script that also updates wrong targets, as a model can do.

| Metric | Scripted | Scripted, confused |
|---|---|---|
| Precision of memories in use | 62/69 | 45/50 |
| Recall | 62/75 | 45/75 |
| Revision accuracy | 34/41 | 27/41 |
| False closures, of closings by a run | 9/54 | 35/72 |
| Missed closures, of memories in use | 7/69 | 5/50 |
| Deletion residue | 0/3 | 0/3 |
| Too much deleted | 0/3 | 0/3 |
| Rebuilt after a deletion | 0/2 | 0/2 |
| Newest view in use | 10/16 | 4/16 |
| Whole state correct | 33/43 | 18/43 |
| Bad evidence | 0/243 | 0/285 |
| Lost with no record | 1/181 | 1/181 |
| Refused with a record | 5/181 | 14/181 |

With `--orders 4`, each of the 30 sampled histories is read in 4 orders. In orders 2 to 4 newer words are
always read before older ones about the same topic. There the state is wrong in 21 of 90. In the
first order, which is not forced, it is wrong in 6 of 30.

## Configuration

Each result file has a manifest: commit, dirty tree or not, `memory_*` flags, hashes of the prompts,
of the data and of `uv.lock`, model, temperature, seed and date. It also has the raw rows, the
failures and the cost. The program refuses to merge results of two modes or two configurations, and
`show --expect` refuses the wrong mode.

The relation set has 366 pairs: see its [README](../../backend/evals/memory/relations/README.md).

## Limits

- Two scripted runs gave the same numbers. A live run will not: the temperature is 0.2, and the
  service can change the model behind its name. Repeat a live run and report the spread.
- The histories are small and written by an AI. The rates are for a comparison of two versions. They
  are not rates for real readers.
- Deletion has 3 cases and rebuilding has 2. Read these as pass or fail, not as rates.
- "Lost" statements have a checkpoint, but no memory. A proposal does not name its event, so the lab
  can only see if the run refused something. The 4 lost ideas of F8 are in "Refused with a record".
- The scripted embedding counts equal words. It does not show how recall works for meaning.
- The relation set is open. No native speaker has checked its Hindi, Kannada and Tamil.
