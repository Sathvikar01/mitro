# Phase 6.3: daily briefing and reading continuity

27 December 2026. Merged with PR #23 (`2d13b6e`) and live since 27 December 2026. Cost: ₹0 to
build, ₹0.75 for the [live check](#the-live-check).

## What was wrong before

| Finding | Effect |
| --- | --- |
| A new day, place or language paid for a new model text | The same scene was paid again |
| Two requests at the same moment could each pay | Double cost |
| A failed model text left only the place and the time | A generic briefing with no reason to go on |
| The time sentence ignored the reader's own minutes | No plan that fits the day |
| Remarks and questions had no rest | The same hook on many days |
| Only the book read last had a briefing | Other open books had none |
| A quotation link moved the saved place | "Continue" opened the wrong page |
| No way to hide a briefing or correct a remark in it | The reader had to look for the memory page |

## What a briefing is now

Place, one supported detail, a reason to go on, a plan for the reader's minutes, and a button that
opens the saved place. The model writes only the scene and the question. The prompt `brief_v1` did
not change. All other sentences are plain code and have their proof beside them.

- **No fitting remark:** the briefing gives the progress in the book.
- **No scene** (limit, failure, new reader): it quotes the line at the place.
- **Seven days away or more:** it says welcome back. It does not count the days or blame the reader.
- **Repetition:** a used remark or question rests for seven days.
- **Corrected or deleted remark:** the briefing is made again, for free, from the saved scene.
- **Cost:** one automatic scene a day for each book, at most three tries. Sound only after Listen.

## Checks

| Check | Result |
| --- | --- |
| Browser walkthrough, desktop | 13 of 13 steps, [log](walkthrough.txt) |
| Browser walkthrough, phone | 13 of 13 steps, same log |
| 10 saved real briefings, built again without a model | 26.4 to 33.9 s, estimated from the text |
| The same 10 on the next day | 24.3 to 33.6 s |
| The same 10 without a scene | 24.6 to 31.6 s |

The walkthrough uses the real API, a local database and a fake Sarvam with saved replies. An earlier
run of both sizes at the same time failed (3 steps and 1 step), because both used the same fake
replies and counters. Run the sizes one after the other:

```
cd backend && uv run python tests/walk_server.py
cd web && node e2e/briefing.mjs desktop <folder>
cd web && node e2e/briefing.mjs phone <folder>
```

| Returning reader | Long absence |
| --- | --- |
| ![Returning reader](1-returning-desktop.png) | ![Nine days away](8-long-absence-desktop.png) |

| Correct a remark | No sound, no story |
| --- | --- |
| ![Correct a remark](4-correct-desktop.png) | ![No sound and no story](7-no-sound-no-story-desktop.png) |

| New reader | Kannada | A quotation keeps the place |
| --- | --- | --- |
| ![New reader](9-new-reader-phone.png) | ![Kannada](10-kannada-phone.png) | ![Quotation](3-quotation-phone.png) |

## Independent review

A separate Opus 5.6 agent, which did not write the code, read it. It found no high defect, 4 medium
and 9 low ones. Astra 6.3 (another model family) read the corrected code after that. Its findings
are in the second table.

| Finding | Result |
| --- | --- |
| A late reply for one book changed the card of another book | Fixed, with a browser step |
| "Mr." counted as a sentence: a cut scene could be only "Mr." | Fixed, with a test |
| "Mr." in a question refused a correct, paid text | Fixed, with a test |
| A very long scene could pass 35 seconds | Fixed: the line of the book takes its place |
| Requests at the same moment could pass the daily number of scenes | Fixed: counted again under the lock |
| A begun plan told the words of the whole plan | Fixed, with a test |
| Old progress after a jump back | Fixed |
| "At your place" quoted another place after a jump | Fixed: no quotation there |
| A second visit from a citation could move the saved place | Fixed, with a test |
| A tab that waited for failed sound paid again | Fixed, with a test |
| Telegram sent a briefing that the reader had hidden | Fixed, with a test |
| Keyboard focus was lost after two buttons | Fixed; the browser step checks one of them |
| A plan made in the same few milliseconds as a briefing could be missed | Fixed: one lock |

| Finding of Astra 6.3 | Result |
| --- | --- |
| After a jump, the briefing named the title of an unread chapter | Fixed, with a test: it gives only the number |
| Sound of a briefing whose memory was corrected in that moment was still given | Fixed, with a test; Telegram checks again before it sends |
| A new daily time or plan removed the record of old questions and remarks | Fixed, with a test |
| A setting changed at the same moment could leave an old plan | Fixed: one lock |
| After the top book was deleted, the next one could have no briefing | Fixed |
| An unnatural Hindi sentence; focus lost after Hide | Fixed |
| Parallel paid calls can pass the daily limit slightly | Open. The app had this limit before |
| A briefing without a story part can be shorter than 20 seconds | Open |

## Remaining defects and limits

- No person outside the project tested this. Nothing here shows that readers return more often.
- One briefing was spoken by the real voice: 27.19 s. The other spoken lengths are estimates.
- The library card, the contents list and the plan still show chapter titles, as before.
- No native speaker checked the fixed Kannada and Hindi sentences.
- The model still writes weak questions and has language faults, mostly in Kannada and Hindi.
- The scene repeats when the reader opens the same place on a later day.
- A briefing without a scene can be shorter than 20 seconds when the line at the place is short, or
  after a jump ahead.
- A long scene can push the remark out of the briefing (1 of the 10 saved ones).
- Telegram was tested only with a mocked bot.

## The live check

A test account on a production build without the public address, before the release. It was deleted after the check.

| Check | Result |
| --- | --- |
| Exact place after the return | Correct |
| Audio | MP3, 27.19 s. Two listeners at the same moment: one paid call. The next one: none |
| Two requests for the briefing at the same moment | One paid scene |
| Quotations | All 3 are in the part that was read |
| Scene at the end of chapter 1 | Both replies of the model were refused. The line of the book took their place |
| Scene in chapter 2 | Valid |
| After the release, on the public address | The same checks pass from saved results, ₹0. No server error |

## How it was deployed

1. Apply `supabase/migrations/20261227090000_briefing_return.sql`. It only adds tables and a column.
2. Deploy the code. Without the migration, the briefing gives an error.

### If the release must go back

1. `vercel rollback <previous deployment>`. The old code works with the new tables: its 432 tests pass on the new schema.
2. Only if the tables must go too, run `supabase/rollback/20261227090000_briefing_return.sql` after step 1.
   On a scratch database, the schema after this file is the same as before the migration, and the migration can be applied again.
