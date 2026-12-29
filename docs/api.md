# API

The daily briefing, plans, Telegram and links between books are in the
[Companion API](companion-api.md).

Base path: `/api/v1`. The interactive description is at `/api/v1/docs`, the OpenAPI file at
`/api/v1/openapi.json`.

Every request except `GET /health` and `GET /status` needs `Authorization: Bearer <Supabase access token>`. The API
takes the reader from the token and never from the request. A token from Supabase anonymous sign-in is
enough: that reader is a **guest**. The API asks the database if a reader is a guest, not the token,
because a token can be an hour older than the change to a full account.

Errors have one form: `{"error": {"code": "not_found", "message": "..."}}`. A book, passage or
highlight of another reader gives the same 404 as one that does not exist.

## Reader

| Request | Purpose |
| --- | --- |
| `GET /health` | State of the service |
| `GET /status` | Codes of the problems of the last hour, for the alerts: `server_errors`, `ai_no_credit`, `ai_failing`, `ai_daily_limit_near`. Public, with no data about readers |
| `GET /me`, `PATCH /me` | Name, and consent to use the reading history. `GET` also has `is_guest` |
| `DELETE /me` | 204. Deletes the account, its imported books and everything about the reader, in one transaction. Later requests with the same token get 403 `no_profile` |
| `POST /sample` | 204. Fills an empty guest account with a scripted history in the two public books. No model runs. 403 `guests_only` for a full account, 409 `not_empty` when there is a history, 503 `no_sample` when the two books are not in the database |
| `GET /usage` | Calls, cost and latency of this reader for each service |

## Books

| Request | Purpose |
| --- | --- |
| `GET /books` | Shared books and own books, with the place in each |
| `POST /books` | Import. Multipart field `file`: EPUB, PDF or text, 4 MB at most. Returns `{book, created}`. 403 `account_needed` for a guest |
| `GET /books/{id}` | Book, chapters and place |
| `DELETE /books/{id}` | Delete an own book |
| `GET /books/{id}/chapters/{number}` | Passages of a chapter |
| `GET /books/{id}/search?q=` | Search the words of the book |

## Reading

| Request | Purpose |
| --- | --- |
| `POST /books/{id}/sessions` | Start a session. The browser makes `session_id` |
| `POST /sessions/{id}/end` | End it |
| `GET /sessions/{id}/wishes` | The wishes for only this session, newest first. None after its end |
| `PUT /books/{id}/progress` | Save the place: `passage_id`, `movement`, `session_id`, `idempotency_key` |
| `GET /books/{id}/highlights?chapter=` | Every highlight and note of one chapter. Without `chapter`: the newest 500 of the book |
| `POST /books/{id}/highlights` | `id`, `passage_id`, `start_offset`, `end_offset`, `note` |
| `PATCH /highlights/{id}`, `DELETE /highlights/{id}` | Change the note, or delete |

`movement` is `read`, `jump` or `marked_read`. Only `read` and `marked_read` move the limit for
answers. A `read` step of more than 120 passages counts as a jump.

## Voice and questions

| Request | Purpose |
| --- | --- |
| `POST /books/{id}/transcriptions` | Form fields `audio`, `seconds`, `language`, `session_id`, `idempotency_key`. 30 seconds at most. Returns the transcript and its `transcript_event_id` |
| `POST /books/{id}/questions` | Ask. See below |
| `POST /books/{id}/words` | The meaning of 1 to 3 words of one passage, in `language`: the usual `word` for it and one sentence. The model sees only that passage. Nothing is saved except the cost. `422 not_a_word` for more words |
| `POST /books/{id}/comparison` | Compare something in this book and in `with_book`, for a `question`. For each book: at most 2 places that share a word with the question, and apart from them the reader's own words about it, each with its memory when there is one. Each book has its own limit, and `up_to_seq` can make the one of this book earlier. `words` is null without memory. Mitro writes no text, and nothing is saved. 503 when a service failed, because "nothing" would be false |
| `POST /explanations/{event_id}/audio` | The answer as MP3 |

```json
{
  "question": "ಇದರ ಅರ್ಥವೇನು?",
  "answer_language": "kn",
  "input_mode": "voice",
  "selections": [{"passage_id": "...", "start_offset": 0, "end_offset": 57}],
  "preset": null,
  "transcript_event_id": "...",
  "session_id": "...",
  "idempotency_key": "..."
}
```

- `answer_language` is `en`, `kn`, `hi`, `te`, `ta`, `ml`, `mr`, `bn`, `gu`, `pa` or `or`. `preset` is `explain`, `translate` or null.
- With `selections` the answer uses those passages and their neighbours. Without them the API
  searches the part of the book that was read.
- The answer has a `status`, the text, and citations with the passage and the place of each quote.
- Status `not_in_text` means that the permitted passages do not contain the answer. Status
  `declined_spoiler` means that the question asks about later parts. The text of both is fixed.
- The same `idempotency_key` returns the first answer again and does not pay twice.

Limits: 30 model calls a minute and 400 a day for each reader, and ₹200 a day for the project.
A request first holds the most that it usually costs, under one lock for the project, and the real
cost then replaces the hold. So requests at the same moment cannot pass the limit together. A hold
ends after three minutes when the server stopped.

A guest has 30 model calls in 24 hours (`GUEST_DAILY_CALL_LIMIT`), and all guests together have ₹40
(`GUEST_DAILY_SPEND_LIMIT_INR`). After that a paid request gives 429 `guest_limit`. The cost of a guest
stays in this sum when the account is deleted or becomes a full account. A question needs about three
or four calls, so 30 calls are about eight questions.

An answer has `memories`: each one with `memory_id`, `kind`, `text` and `note`. The note is the sentence
about the reader. It is `null` when a wish only changed the form of the answer. Status `from_memory`
means that the question was about the reader's own earlier words. Each one also has `earlier` (what the
reader thought before a change of view, or null) and `thread` (`id`, `reason` and the `pages` of the same
idea in other places, or null). They are computed at each request ([living memory](living-memory.md)).

## Memory

| Request | Purpose |
| --- | --- |
| `GET /memories?part=&book_id=&q=&kind=&in_use=&before=&limit=` | One page of the memories, newest first, with status, book, versions and the events that prove them: at most 100. `part` is `pages` (the journal), `wishes` or `closed`. Each word of `q` stands in the memory, in the reader's words behind it, or in the words of the book. For the next page, `before` is `<updated_at>_<id>` of the last memory. `corrected` says that the reader wrote the version after it |
| `GET /memories/{id}` | One memory, for a link. 404 when it was deleted |
| `GET /memories/books` | The books with an active memory: `id`, `title`, `author`, `edition_label`, `created_at` |
| `POST /memories` | Keep the reader's own words as a memory: `event_id` of a reflection, or `highlight_id` of a note. No model runs. The same words again give the same memory |
| `POST /memories/consolidation` | Read finished sessions that are not read yet. A second call changes nothing. After the reply, a [look back](architecture.md#looking-back-at-earlier-sessions) can start |
| `POST /memories/{id}/correction` | Replace a memory with the reader's version: `text`, `idempotency_key` |
| `POST /memories/{id}/retraction` | Stop using a memory. It cannot come back from old events |
| `PUT /memories/pins` | Set the pinned wishes and their order: `memory_ids`, first one first, and `before`, the order that the reader saw. 409 `pins_changed` when another device changed it. 422 `pin_budget` above 3 wishes or 600 characters |
| `GET /memories/{id}/versions?here=&up_to_seq=` | How a thought changed, oldest version first, with the words that made each version. With a book and a place in it, later versions stay out |
| `GET /memories/archive?up_to=` | The books that a copy of the Journal can have, with the number of pages of each. The pages without a book stand last, with no id. `up_to` is `read` (as far as the reader has read, also the default) or `here` (only up to where they are now) |
| `POST /memories/archive` | The copy as a zip file with Markdown files, for `book_ids`, `without_book` and `up_to`. It has only what is there at that moment |
| `GET /memories/{id}/near` | At most 3 pages of other books that are close in meaning, as a hint. Without linked and hidden pairs, and without a page that has evidence after the furthest place in its book |
| `GET /memory-links` | The links between two pages, newest first, each with both whole pages. A link is left out while one of its pages is not in use or is after the furthest place in its book. At most the 200 newest |
| `POST /memory-links` | Link `one` and `two`: `relation` is `same`, `different` or `own`, and `own` needs a `name` of at most 60 characters. The same pair again changes the relation. 409 when a page changed in the meantime |
| `PUT /memory-links/hidden` | Do not show the pair `one` and `two` as a hint again |
| `DELETE /memory-links/{id}` | Remove a link. Both pages stay, and the pair does not come back as a hint |
| `GET /insights` | What Mitro noticed: a `thread` (the same idea again) or a `change` of view, at most the 20 newest. Only while all its memories are in use and all words behind them are on pages that were reached. The [contract](living-memory.md#api) has the fields. `seq` and `chapter_title` of a page are null when the words have no place in a book |
| `POST /insights/seen` | The reader has seen these `ids` |
| `POST /insights/{id}/dismissal` | It is not right. It never comes back |
| `POST /books/{id}/moments` | An earlier thought that belongs to the place `seq`, in the session `session_id`: `{"moment": null}` for most places, and also when a limit is reached or a service failed. The same place gives the same moment again without a second payment |
| `POST /moments/{id}/dismissal` | This thought does not come back beside a page |
| `POST /memories/{id}/every-book` | Let a wish for one book count in every book |
| `POST /memories/{id}/restoration` | Use a withdrawn memory again. A replaced version gives `memory_changed` |
| `DELETE /memories/{id}?in_use=` | Delete a memory, its earlier versions and their corrections. A newer version stays. With `in_use=true` the reader saw it in use, so a version that Mitro put in its place goes too |

A new wish is a statement: `POST /statements` with `PREFERENCE_STATED`, `preference: "in_own_words"`.
Its `scope` is `session` (with `session_id` and `book_id`), `book` (with `book_id`) or null for every
book.
A memory of another reader gives 404. A memory that changed in the meantime gives 409.

## History

| Request | Purpose |
| --- | --- |
| `GET /history?type=&before=&limit=` | One page of the entries of all books, newest first: at most 100. `type` is `session`, `question`, `reflection`, `wish`, `highlight` or `note` (what the reader wrote), and it applies before the page is cut. `next` is the `before` of the next page, or null |
| `GET /books/{id}/questions?chapter=` | Every answered question whose first quote is in this chapter |
| `POST /statements` | Record a reflection or a preference in the reader's own words |
| `DELETE /events/{id}` | Delete one event and every memory that depends on it |
| `DELETE /history?book_id=` | Delete the history and the memories that depend on it |
