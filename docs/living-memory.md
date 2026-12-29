# Living memory

Mitro has two layers. **Memories** are what the reader said; only the reader's own newer words change
them. **Links** are what Mitro noticed between them. A link never changes a memory, each side has the
reader's exact words as proof, and the database deletes it when a memory or a statement behind it goes.

## Dream

1. `dream.consolidate`: read the words of finished sessions, and make or change memories (unchanged).
2. `review.review` for each book, then once across books (`memory_reviews.book_id is null`):
   compare new memories with the closest older ones. Kinds in `memory_suggestions`:
   `repeat` = a thread, `conflict` = a change of view (exactly two memories, the older one is the past),
   `duplicate` = the same thought (never shown, only used to leave out the second one).
3. A second question must say that the reason is fair. For notes that share an idea, `meaning.shared` reads
   each note alone. For a change of view, `meaning.check` reads both together.

It runs at the end of a session, when the reader comes back, and from the schedule for readers who left
(`app.claim_dreams`, role `companion_service`; `companion_settings.dreams_enabled` turns it off).

## API

`Page` = `{memory_id, text, words, said_at, book_id, book_title, seq, chapter_title}`; `words` are the
reader's exact words and `text` is Mitro's sentence. Pages stand in the order in which they were said.

| Request | Reply |
| --- | --- |
| `GET /insights` | `[{id, kind: "thread" \| "change", reason, across_books, created_at, seen, pages: Page[]}]`, newest first, at most 20 |
| `POST /insights/seen` `{ids}` | 204 |
| `POST /insights/{id}/dismissal` | 204, and these memories are never linked again |
| `POST /books/{id}/moments` `{seq, session_id}` | `{moment: Moment \| null}` |
| `POST /moments/{id}/dismissal` | 204 |

`Moment` = `{id, relation: "answers" \| "echoes" \| "against", seq, passage_id, quote, page: Page}`: an earlier
thought (`page`) that belongs to the page that the reader has just reached. `quote` is from the book.

Each item of `memories` in an answer can have `earlier: Page | null` (what the reader thought before a
change of view) and `thread: {id, reason, pages: Page[]} | null` (other places of the same idea).

`GET` and `PATCH /companion/settings` have `dreams_enabled`.

## In the reader

`web/lib/moments.ts` decides when to ask for a moment: at a new chapter, or eight passages after the last
question, when the reader rests there for 1.5 seconds and the place is saved. A jump, or more than 24
passages at once, is not reading. A moment is a note in the margin. On a phone it is a small sign beside
the passage that opens a sheet, so the text never moves. It is off without memory and in focus mode.

## What the live runs showed (29 December 2026)

`backend/scripts/living_demo.py` reads two books in five visits through the real API and the real model. It has
ten checks. Three runs in a row gave 27 of 30, and 9 of 10 in each run. One run costs about INR 0.10.

- No moment came where nothing belonged, and the visit without memory left nothing, in all three runs.
- Dreams ran alone after a visit that the reader only closed, and the garden came back at its door, in all three.
- The three misses were three different checks: one link in one book, one link between two books, one moment. In
  each one Mitro said nothing. It said nothing wrong.
- `shared_check_v1` gave the right verdict for 9 cases, 3 times each. Six of the cases were false links.

Limits:

- These are two books and one invented reader. A real reader can show other mistakes.
- The model is not the same each time. A close pair that gets NO is not compared again until one of its notes
  changes or a new note is close to it.
- `meaning_check_v1` sometimes refuses a correct note, and then that thought is not kept. This protects the
  memory from wrong notes, so living memory does not change it.
