# Privacy

What the app keeps about a reader, who can see it, and what a deletion does.

## What is stored

| Data | Content | Seen by |
| --- | --- | --- |
| Events | Questions, highlights, notes, reflections, wishes, corrections, times | The reader |
| Memories | Short sentences made from these events, with the ids of the events | The reader |
| `memory_spans` | The exact words of the reader behind a memory, and their place in the event. They go with the event or the memory | The app |
| `memory_waiting` | The id of an event that Mitro could not read yet, how often it tried, and the reason as a code. No text | The app |
| Briefings, plans, links between books | The words, the passages they come from, and the audio of the briefing | The reader |
| The story so far | A short text for each chapter that the reader read and asked about, with the passages it comes from. No word about the reader | The reader |
| Companion settings | Time zone, time of the message, minutes a day, books for the year, permission for messages, the end of a pause, and if Mitro may read while the reader is away | The reader |
| Telegram link | The number of the chat, and the book that the reader chose for it. Mitro uses it only after the reader confirms | The app |
| `deliveries` | Day, state, time and kind of each message, and the id of the book or highlight that it was about. No text | The app |
| `memory_runs`, `memory_proposals` | Counts, times and reason codes. No text of the reader | The reader |
| `memory_reviews` | Which memories a look back has read, for each book and across books: ids, counts, times, codes. No text of the reader | The reader |
| `dream_turns` | When the schedule last read the words of a reader. No text | The app |
| `memory_suggestions` | A short sentence of the model about two or more memories, with the ids of the memories and the events. It can repeat the reader's words. No page shows it yet | The reader |
| `server_errors` | The pattern of a route, the class of the error and the time, for 14 days. Nothing about the reader | The team |
| `model_calls` | Service, tokens, time, cost. No text of the reader | The reader |
| Server logs | Codes and ids. No question, note or memory | The team |

The streak, the goals and the milestones have no table. The app counts them from the reading times each time.
For the meaning of a word, Sarvam receives the word and its passage. Mitro does not keep the word.

Row level security applies to each table. The team can use a history only when the reader agrees in Settings.
Recordings are not stored.

Sarvam receives the question, the passages, and the wishes of the reader. To choose a note, it receives
the six memories that are closest to the question, with the words of the reader and of the book behind
them. When the reader asks for their own words, a small call receives at most 8 of their earlier questions, notes, reflections and marked lines from this book. When there are more, their text also goes to the embedding model. For consolidation it receives the reader's own words of finished sessions. When the owner turns on the look back at earlier sessions, it receives new memories, the ones closest to them and the reader's own words behind them. For a briefing it receives the passages
near the reader's place. It reads the finished text aloud, and this text can hold one sentence of the
reader. For the story so far it receives the passages that the reader has read, and nothing about the reader. For a link between books it receives passages that the reader has read in both books.

## Guests

A visitor can read and ask without an account. Supabase makes a user without a name or an email, and
the same rules protect the data. The browser holds the only key: a guest who signs out or clears the
browser cannot come back. With an email and a password the guest becomes a full reader and keeps
everything.

- `model_calls.by_guest` marks a call of a guest. The sum for all guests needs it.
- The schedule deletes a guest who is older than 30 days and did nothing in the last 30 days.
- "Try the sample" writes a **scripted** history into the account of that visitor only. The memories in
  it are the exact words of the script, and its two answers were recorded from Mitro on 2026-12-25. The
  account gets the mark `is_synthetic`, so no research export contains it.
- The sample stays when the guest makes a full account. "Delete the history" removes it. The mark
  `is_synthetic` stays also then, so an export never contains this reader.

## Reading while the reader is away

After a session, Mitro reads the reader's own words, makes memories from them, and looks for links between
the memories, also between books. This also happens when the reader closed the app: a schedule starts it 20
minutes after the last reading or later. It sends the words to the same language model as a question does.
It never reads words that were written "without memory".

The setting "read while I am away" (`dreams_enabled`) is on at first. When the reader turns it off, Mitro
reads the words only while the reader uses the app. Words "without memory" need no setting.

A link never changes a memory. When the reader deletes a memory or a statement behind it, the link goes too.

## Telegram

Telegram is off until the owner sets a bot token, and off for each reader until the reader turns it on.

- The reader opens a link from Settings. The bot shows the masked account and waits for `/yes`. A link
  that somebody else sends you cannot take your chat without this step.
- Mitro writes only to a linked chat with messages turned on, once a day at most, never in the night.
- After 14 days without reading, the messages end by themselves, until the reader reads again. A message
  can say how many days it has been. It says this once, without blame.
- When a streak of two days or more ends at midnight, the message of the day says it in one last line.
  The owner chose this on 2026-12-29, like the streak warnings of other reading and learning apps.
- `/stop` in the chat, or Settings, ends it at once. `/pause` holds the messages back for up to 30 days.
  The permission is read again just before sending.
- Telegram sees the messages, the voice notes and the audio. A message can hold words that the reader
  marked or wrote. Mitro deletes the transcript of a voice note that was only an order, for example for a
  plan, a pause or a stop. A thought becomes a note in History.

## What the reader can do with a memory

| Action | Effect |
| --- | --- |
| Correct | The reader's version takes its place. The old version is closed and not used again |
| Stop using | The memory stays on the page under "Set aside". Old events cannot bring it back. A suggestion about it does not count while it is set aside |
| Save a copy | A zip file goes to the reader's own device. Mitro keeps no copy of it. A page that the reader deletes later stays in files that they saved before |
| Delete | The memory, the version that Mitro put in its place a moment before, its earlier versions, the corrections with their words, the notes in earlier answers that used it, and each suggestion about it are deleted |
| Delete the evidence in History | Each memory that depends on this event is deleted too, and each suggestion that read its words. An older view that only these words closed is in use again. The other words behind a deleted memory are read again, so a memory from them alone can come back |
| Delete a memory with a removed connection | The note of the connection is deleted. The decision to remove it stays, without words of the reader |
| Delete the history | Each memory that depends on it is deleted too. So are the suggestions, the story so far, the book of the chat, and what the sent messages were about |
| Delete the account | The sign-in, the imported books and every row about the reader are deleted at once. Only the cost rows (`model_calls`) stay, without the id of the reader. Backups and the sign-in logs of Supabase end by their own time |

After "Delete", the reflections and questions that the memory came from stay in History, because
they are the reader's own words. They are read once and never again, so the memory does not come back
from them. To remove these words too, delete them in History.

To delete an old version under "Set aside" does not touch a newer one that is in use.

A claim that the reader closed can become active again in one case: the reader says it again in new
words after that. A claim that Mitro closed also comes back when the words that closed it are deleted.

A text of an earlier **answer** is not changed by a deletion. An answer can contain a wish only as its
form ("short"), and the check stops an answer that repeats a memory outside a note.

## What is never kept

No level of knowledge, no personality, no habit, no health, faith, politics, caste or sexuality. The
gate refuses such sentences by fixed patterns, and the prompt forbids them. Patterns do not find
everything: a reader who sees such a memory can delete it on the Memory page.
