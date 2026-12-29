# Memory phase 1: measurement

Baseline: commit `5a0f693`, all flags at their defaults. Everything here is scripted: no paid call
was made. A scripted result shows what the code does with a given proposal. It says nothing about
how good the model is.

## Baseline outcome of each defect

`backend/tests/test_integrity.py`: 36 cases fail at the baseline. Each one has a strict `xfail`, so
the fix must remove the mark. Each was also run without the mark, and fails for the reason below.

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
    uv run pytest -q -n 4 tests/test_integrity.py --runxfail      # shows the reason of each failure
    uv run python -m scripts.memory_ops run --out OUT.json        # 43 histories, about a minute
    uv run python -m scripts.memory_ops run --out OUT.json --confused --orders 4
    uv run python -m scripts.memory_ops show OUT.json --expect scripted
    uv run python -m scripts.memory_ops relations                 # checks the relation set
    uv run python -m scripts.memory_ops closings-sql              # prints a read-only query

`run` makes a database `ops_*` and drops it at the end. A run that is killed leaves it behind.
The query of `closings-sql` counts suspicious past closings. The owner runs it; the script does not.

Live mode pays for calls. It needs `--live` and `--max-inr`, and stops at that limit. It has not
been run: only the stop was tested, with a fake service.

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
