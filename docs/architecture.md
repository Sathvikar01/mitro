# Architecture

One web application and one Python application, deployed together. There are no background workers,
no queues and no agents. One database schedule calls the API every 15 minutes for the Telegram messages and for the words of
readers who left. One kind of work, the [look back](#looking-back-at-earlier-sessions), can run after a reply.

```mermaid
flowchart LR
  subgraph Browser
    UI[Reader, Library, History, Memory]
    Mic[Microphone, 28 s at most]
  end
  subgraph Vercel["Vercel, Mumbai"]
    Web[web: Next.js]
    subgraph API["api: FastAPI"]
      Reading[reading: books, place, highlights, history]
      Ingest[ingestion: EPUB, PDF, text]
      AI[ai: route, retrieve, answer, check]
      Events[events: validate and record]
      Memory[memory: propose, check, write, recall]
    end
  end
  subgraph Supabase["Supabase, Mumbai"]
    Auth[Auth]
    DB[(PostgreSQL with row level security)]
  end
  subgraph Sarvam
    STT[Saaras v4]
    LLM[Sarvam-105B]
    TTS[Bulbul v4 Flash]
    TR[Translate]
    EM[Embeddings]
  end
  UI --> Web
  UI -->|sign in| Auth
  UI -->|token| API
  Mic --> AI
  Reading --> DB
  Ingest --> DB
  Events --> DB
  AI --> STT & LLM & TTS & TR & EM
  AI --> Events
  Ingest --> EM
  Events --> Memory
  Memory --> DB
  Memory --> LLM & EM
  Memory --> AI
```

## One voice question

```mermaid
sequenceDiagram
  actor R as Reader
  participant A as API
  participant S as Sarvam
  participant D as Database
  R->>A: recording
  A->>S: Saaras, transcribe
  A->>D: VOICE_TRANSCRIBED (original transcript)
  A-->>R: transcript, open for correction
  R->>A: question and selected words
  A->>D: QUESTION_ASKED, and TRANSCRIPT_CORRECTED when the text changed
  A->>A: choose the route with fixed rules
  alt words are selected
    A->>D: selected passage and its neighbours
  else question about the book
    A->>S: translate the question to English, embed both
    A->>D: full-text and vector search, only up to the reader's place
  end
  A->>D: the wishes and the six closest notes of this reader
  par at the same time
    A->>S: Sarvam-105B, one generation, without the notes
  and
    A->>S: Sarvam-105B, choose the notes that belong to the question
  end
  A->>A: check layout, language, quotes, names and notes about the reader
  opt a check fails
    A->>S: one correction
  end
  A->>D: EXPLANATION_GENERATED and model_calls
  A-->>R: answer with quotes
  R->>A: audio, please
  A->>S: Bulbul
  A-->>R: MP3
```

## Decisions

| Decision | Reason |
| --- | --- |
| The browser talks to the API, and the API talks to the database | One place validates events. Supabase's own REST API is off, because it let a reader write events with any author |
| The API signs in as `serene_api`, which owns nothing, and takes the identity of the reader for each transaction | Row level security applies to every query. A forgotten filter in Python does not leak data |
| Tagged text and a parser, no JSON mode | JSON modes broke Kannada in tests, see [audit](audit.md) |
| Word search and embeddings together | Each one alone found fewer passages. Kannada words never match English text |
| Fixed rules choose the route | One generation for an ordinary question. No model decides what runs next |
| Consolidation in a request, also in that of the schedule | One start per session is enough, and there is no worker to run or watch |
| One table `memories` with closed versions | A correction points to the version before it. A closed row stops old evidence from bringing the claim back |
| Table `paid_starts` with a hold for each request | The cost is known only after the call. Without a hold, requests at the same moment all pass the daily limit |
| 75 s for one question, in the one client that calls Sarvam | The web page stops to wait at 90 s. A call after that costs money for nobody |
| A trace in the answer event, with ids and steps only | It answers "why did Mitro say this" without a copy of the reader's words |
| A guest is a user of Supabase, not a second kind of reader | The same rows, rules and routes serve both, and a guest who adds an email keeps everything. `app.is_guest()` asks the database, because the token can be an hour old. All guests share one daily sum under the lock of the holds: a new guest is free to make |
| Table `model_calls` beside `reader_events` | Cost and latency are not part of a reader's history. It holds no text of the reader |
| The device keeps the reader's place until the server confirms it | A slow or lost connection does not lose the place. The server ignores a repeated save |
| Audio is made on request and not stored | Speech is the most expensive part. A voice question plays at once, a typed question waits for a click |
| Vercel Services (Beta) | Web and API ship as one version on one address, so there is no CORS and no version difference |

## The spoiler boundary

`reading_progress` has two values. `current_seq` is where the reader is. `furthest_seq` is how far
the reader has read. A jump through the chapter list moves only the first one. The reader can say "I
have read up to here", or "I have finished this book" at the end.

1. Retrieval uses only passages up to `furthest_seq`. Selected words are always allowed. In a passage
   after that place, the rest of the passage is not: the prompt, the quotes and the name check get
   the selected words only.
2. Fixed patterns in each language decline questions such as "how does it end" without a model.
3. The prompt forbids remembered knowledge and hints.
4. Every quote must exist in a permitted passage.
5. A name that the book uses only later stops the answer. One correction follows, then an error.
6. A small second call (`ai/claims.py`) reads each sentence beside the same passages: shown there, a
   marked reading, the meaning of a word, or no proof. Sentences without proof at the end are left out.
   Another gap leads to one correction, which does not repeat the sentence. Without this check no
   answer, briefing or recap is shown, spoken or saved. Only the ready-made button Translate has no check.
7. When the permitted passages do not contain the answer, a fixed sentence says so. No word of the
   model is shown, because no quote proves it. An older saved answer is shown in the same way.

A reader who went back can choose "Only up to here" (`up_to_seq` in the question). Then the same steps
use that passage as the limit, also in a finished book. A note on an early page can tell the end when
the reader wrote it later, so the notes and the own words also need an early date: `REACH` in
`memory/recall.py` takes the reader's furthest place at the moment of the words. Wishes still apply.
Saved answers with a later limit stay closed beside the text until the reader opens them. The place,
the furthest place and the end of the book do not change.

These steps make spoilers rare. They do not make them impossible: the model has read famous books,
and the check of step 6 is a model too.

## Memory

The model proposes, fixed rules decide, and one component writes. This is the idea of
[Serene](https://github.com/anantamlab/Serene). No code of it is used, because it has no licence.

```mermaid
flowchart TD
  E[Reader events of finished sessions] --> D[Dream: one Sarvam call for up to 24 whole events]
  D --> P[Proposals: add, update, retract]
  W[Wish in the reader's own words, answer language] --> V
  P --> V{Gate: fixed rules}
  V -->|passes| S[Single writer]
  V -->|fails| X[(memory_proposals: reason code, no text)]
  S --> M[(memories)]
  M --> Q[Recall: the six closest notes]
  Q --> K[Pick: which of them belong to the question, then a second check of each one]
  K --> A[Shown next to the answer, in the reader's own words]
  M --> C[Memory page]
  C -->|correct, stop using, delete| S
```

| Kind | Content | Example |
| --- | --- | --- |
| episodic | What the reader asked, one time | Asked why Alice was bored |
| semantic | A thought that the reader stated | Thinks that the Rabbit is afraid of the Duchess |
| preference | A wish that the reader stated, in the reader's own words | Please keep the answers short |

A reader can also keep a note or a reflection word for word ("Keep for answers", `POST /memories`).
That memory is there at once, without a model, with `typed` and the event as its proof. It takes the
place of a sentence that Mitro made only from the same words, and no later run reads those words. The
same note again gives the same memory.

Progress, language and place stay ordinary application state. The system does not keep a level of
knowledge, a personality, a habit or a sensitive attribute.

### When it runs

It reads events of closed sessions, and wishes at once. Three things start it:

- the end of a session;
- the browser, when a session starts and when the Memory page opens;
- the schedule, for readers who left without an end of the session (`memory/schedule.py`).

`POST /companion/tick` sends the messages first. Then it asks `app.claim_dreams` for one reader after the
other: no reading for 20 minutes, words or memories that are new, `dreams_enabled` not turned off, and one
turn in six hours. It closes the open session at its last activity, reads the words and looks back. One call
takes at most 5 readers and 120 seconds, and starts no reader with less than 40 seconds left. A failure of
one reader does not stop the others. It works without Telegram: `python -m scripts.setup_telegram schedule`.

1. **Claim.** One transaction with a lock for this reader takes the next events and opens a run. A
   second request finds the open run and stops. It does not pay for a model call.
   An event is never cut, because its end can take its start back. Long texts fill a batch earlier, and
   the others wait for the next one.
2. **Find what can change.** The prompt has at most 30 memories. When the reader has more, half of the
   places go to those that are closest to one of the events, by one cheap call for vectors or by rare
   words. The other half goes to the newest ones.
3. **Propose.** One call, outside a transaction. Text of the reader is shown as quoted data. Answers
   of the model are not in the input at all.
4. **Check and commit.** One transaction writes the memories, the outcome of each proposal and the
   checkpoint. When it fails, nothing is written and the events stay unread.

After three failures in a row the system waits six hours before it pays again. A run that is older
than three minutes was cut off, and another one can take its place.

### Looking back at earlier sessions

A run reads each event one time, so two notes from sessions weeks apart may never be compared again.
`memory/review.py` looks at them together and **only suggests**. It never changes a memory, a correction or
a checkpoint. `MEMORY_REVIEW_ENABLED=false` turns it off. There are three kinds of suggestion:

- `repeat`: one idea of the reader comes back in different places. It is the only kind across books.
- `conflict`: a change of view. It has two statements, and all words of one are older than all words of the
  other. The older one is the past. A question is not a view. "A, then B, then A again" is refused.
- `duplicate`: the same thought two times. Both stay as they are.

How it works:

- **When.** After each reading of new words: after the reply to the end of a session or to
  `POST /memories/consolidation`, and from the schedule. At most 3 single books, then once across the books.
  While words still wait, it is too early.
- **One book.** Only with new memories from at least two finished sessions: the run that made the memories
  of one session has compared them already. Words outside a session count as one session for each day.
  What did not fit in one review goes into the next one.
- **Across books.** One new memory is enough, when another book has one too. Such a review has no
  `memory_reviews.book_id`. What it has read is counted apart from the reviews of one book.
- **What it reads.** At most 12 new memories, the 3 closest ones for each (of the same book, or of other
  books), and the reader's own words behind them. No answer, place, wish, closed memory, words "without
  memory" or thought about a page that is not read yet.
- **What counts as new.** Each finished review keeps the ids that it read. The id of a memory is its
  revision, so nothing is paid for two times. A memory that the reader uses again is new.
- **Check by rules.** Two to five known memories, one of them new, an exact quote from the words behind each
  one, a reason that fits its kind, no judgement about the reader, no order and no name from a later page of
  each book. Before the save, each memory must still be active.
- **Check of the reason.** A second call compares the reason with the words behind it: each note alone
  for a shared idea (`meaning.shared`), and both together for a change of view (`meaning.check`).
  Without a clear yes, the reason code is `unsupported`. When the call fails, nothing is saved.
- **Dismissed.** When the reader says that a suggestion is not right, no later one can hold two of its
  memories.
- **Limits.** The lock, the lease of three minutes and the six hours after three failures are those of
  the run above, with runs of its own (`memory_reviews`). No correction of a bad reply.

A suggestion counts only while all its memories are active. When a memory or a statement behind it is
deleted, the database deletes the whole suggestion, because its reason can repeat the words.

### A session without memory

The reader can choose "Read without memory" in the Journal of the open book. The choice ends the
session and starts a new one with `reading_sessions.without_memory`. Answers then use the book only.
Each event carries `reader_events.without_memory` from the moment it is written, and no run, answer,
message or connection reads such an event, also not later. The page also says it in each request
(`x-mitro-memory: off`), because a session can fail to start or be deleted. The place in the book is
saved, and History shows everything. It is not the research choice in the settings.

### How a thought changed

A new version closes the one before it and points to it. The Journal shows this line, oldest first
(`versions_of`): the words of the reader, their chapter and their date. The day when Mitro read them
or when the reader corrected Mitro stands apart. When a version was corrected, its sentence was a
mistake of Mitro and never a thought of the reader, so it is not shown. A deleted version leaves the
line. With "only up to here", a version with evidence from later in the book leaves no trace.

### What the gate checks

| Rule | Reason codes |
| --- | --- |
| Layout and size | `bad_action`, `bad_kind`, `bad_length`, `not_english` |
| The event exists, belongs to the reader and is in this batch | `unknown_event` |
| Each quote is in the event, and the event has the reader's own words | `quote_not_in_evidence`, `no_reader_words` |
| A wish changes only a wish that counts in the same place | `other_scope`, or a new wish |
| Only a request of the reader changes a pinned wish | `pinned`, or a new wish |
| Only a reflection, a note or a stated wish proves a wish or takes a memory back | `not_a_statement` |
| The event decides the kind, whatever the model gave: a question is episodic, and a statement without a wish or a taste is semantic | changed, not rejected |
| No judgement about the reader, and no taste that the reader did not state | `forbidden_inference`, `first_person` |
| No order to the assistant from a book or a note | `instruction` |
| The memory that changes is active, belongs to the reader and is still the version that the model saw | `unknown_memory`, `stale_revision` |
| Words that the reader wrote are not changed by the model | `reader_wrote_it` |
| A corrected memory changes only because of words that the reader wrote after the correction | `older_than_correction` |
| Only words that are newer than a memory change it | `older_statement` |
| A thought does not close a wish, and a wish does not close a thought | `other_kind`, or a new memory |
| The words are about the same thing as the memory, by the words that both have (`is_about`). If not, both stay | `not_related`, or a new memory |
| "I was wrong about X", and no word names the memory: the take-back question must say BACK | A new memory beside the old one |
| Only with `memory_relation_check_enabled`, off by default: a small call says what the words do to the memory. It can only stop a change | `not_related`, `unclear_relation` |
| No source is cut off: a memory names all its sources | `too_much_evidence` |
| No second copy in the same book, and nothing that the reader closed before | `duplicate`, `already_closed`, `no_change` |
| No name from a later page | `unread_name` |
| Who only asks has not said what they believe | `question_as_belief` |
| The sentence says what the reader said: a small second call compares it with the whole words | `changed_meaning`, `unclear_meaning` |
| The reader takes this memory back: a small call reads the memory and the later words | `not_taken_back` |

A second statement that says the same is one more source of the first memory (`memory_support`), and
the journal shows both. A denial or the opposite word is a claim of its own. The memory goes with the
statement that its sentence was made from, and then the other sources are read again. A deletion of
another source takes only its link away. The model names the memory that a thought repeats (`SAME M3`).
Code refuses the link when only one of the two has a "not". The check of the meaning must say yes two times,
and the new sentence must add nothing. Without the link, the thought is a memory of its own. A new memory
that has the same words as an older one, or nearly the same vector, is linked without these checks.

A wish is copied from the event. The model only points to it. The database checks owner, evidence
and status again, and only the role `memory_writer` can write. These rules prove where a memory
comes from. They do not prove that its sentence is right: in the frozen evaluation, a judge found 4 of
65 memories without support ([data](reports/memory-eval-judge.json)).

### The exact words, and what waits

`memory_spans` keeps where each quote stands in the statement: the event, the start and the end, counted
in characters from 0. The database compares it with the event and refuses a wrong place. Memories from
before 20261229140000 have no places, and a retraction keeps only the ids of its events.

Each proposal of a run is `accepted`, `rejected` or `deferred`. An event gets its checkpoint in the same
transaction as its memories, and only when all proposals that name it are decided. When the target of a
proposal changes during the run, the proposal is deferred and its events are read again.

A failure that the words can cause (a cut or broken reply, a refused request) counts a try in
`memory_waiting`. The next batch is smaller: 24 events, then 6, then 1. After 3 tries the event is
`exhausted`: no run reads it by itself, and it never looks read. Delete its row to try it again. A failure
of the service (no credits, too many requests, a timeout) counts no try. A repeated run writes nothing twice.

After a deletion the older view that only the deleted words closed is in use again, and the remaining
words of a deleted memory are read again. What the reader corrected, stopped or deleted stays away.

### Which notes belong to a question

A **wish** is about the form of the answers ("use an example", "two sentences", "explain in Hindi"). It
applies to every answer. A **taste** ("the Mouse is my favourite", "I like short Hindi stories") is not a
wish: like every other memory, it must belong to the question. `is_wish` in `memory/recall.py` makes this choice with word lists. What the reader typed
in the field for wishes is always a wish, also after a correction (`memories.typed`). For the other
memories there are three steps below (`memory/recall.py`, then `memory/pick.py`).

The reader chooses where a wish counts (`memory/wishes.py`). A wish for **this session** stays an event:
no run reads it, and it ends with the session. A wish for **this book** is a memory with that book. A wish
for **every book** has no book. The narrower one goes first in the prompt, and when they do not fit together
the first one counts. It never closes the broader one, so that one is there again later. A wish that Mitro
finds in a reflection counts only in its book, until the reader says "Use in every book".

The reader can **pin** up to 3 wishes with 600 characters together (`memory_pins`). They go into every
answer where they count, in the order of the reader, and other wishes cannot take their space. The page
shows the space, and a wish that does not fit is refused before it is saved. Only a request of the
reader pins, moves or unpins: no run pins a wish, changes a pinned one or takes it back. A pin gives
priority and nothing more: the language, the exact quotes, the place in the book and "Read without
memory" stay as they are.

The reader can **link** two pages of the Journal and say how they belong together (`memory_links`). Mitro
shows pages of other books that are close in meaning as a hint, with a limit that no set measured, and it
never makes one of these links itself. The answers do not read them, so the words of one book do not come into an
answer about another one. A correction of the reader moves the link to the new version. A link is not shown
while one of its pages is not in use, or while its evidence is after the furthest place in its book. When
a run of Mitro changes a page, because the reader said something new, the link stays with the old version
and is not shown. The reader can link the new version again.

What Mitro itself noticed between memories is something else (`memory/insights.py`, and
[living memory](living-memory.md)). An answer uses it in two ways, without a call:

- **What counts now.** When a change of view joins two memories, the older one is no candidate. The newer
  one takes its place, also when only the older one is close to the question. Of the same thought said
  twice, only the last one is a candidate. A newer view about another book, or about a page after the
  limit of the question, changes nothing. "What do I think of him now?" and "What did I think at first?" use
  the same links to show the right side (`own_words.of_time`). A comparison shows both.
- **What stands beside it.** A note next to an answer has `earlier`, the view before the change, and
  `thread`, other places of the same idea, also in other books. Both are computed when the answer is
  read and never go into the call. So old answers get them too, and lose them after a dismissal or a deletion.
  When the reader asked with "only up to here", words from after that place stay away, also later in History.

A change does not count any more when the reader says the older view again after it.

### Moments: a thought comes back while reading

When the reader reaches a page, `memory/moments.py` looks for an earlier thought that belongs there: the
page **answers** a question of the reader, **echoes** what they noticed (also in another book), or speaks
**against** what they thought.

The first steps are free. The session uses memory, the page is not after the furthest place, no look was
within 8 passages, and the session has had fewer than 4 looks and 2 moments. Then the memories closest to
the last 6 passages are candidates, at most 4. A thought comes back only for passages that the reader had not
read when they had it, and not from the same chapter of the same session. Older views, dismissed thoughts and
those shown in the last 14 days stay out. Without a candidate there is no call.

One small call (`moment_v1`) then gives a relation for at most one note and copies 4 to 25 words of the
book. Code finds these words in a passage, or there is no moment. Only a question can get an answer. No
sentence of the model is shown or saved. The look is written before the call, so two requests for one place
pay once, and it goes when the service fails or needs more than 4 seconds. The reader never sees an error.
No set has measured the prompt or these limits yet.

The reader can **compare** the open book with another one that they have opened (`ai/compare.py`). Only
this request looks into a second book: an ordinary answer stays in its own. Each book is searched alone,
and its own limit removes the later pages before anything is ranked. A place must share a word with the
question, because a search by meaning always finds something. The prompt that finds the reader's own words
for an answer (`own_words_v1`) does the same here, one time for each book that has such words. No set
measured it for questions about two books. The page shows the places and the words apart, says when a book
has none, and writes no text of its own.

The reader can save **a copy of the Journal** as a zip file with Markdown files (`archive.py`): a short
index, a folder for each book and a file for each page, with the links between linked pages. The words of
the reader stand apart from the sentence of Mitro. The file names have a hash of the first version of a page
and of the book, so equal titles, a new title and a correction do not break a link. No id of the account,
a memory or an event is there. Only the link to a place has the id of the book, because it opens the book
in Mitro. A quote from a book has at most 300 characters. Pages that are set aside, wishes about
the answers and statements that no run has read yet are not in it. Nothing is published, and the
database stays the source.

1. **Candidates.** The database gives the wishes and the six notes that are closest to the question. Fixed
   rules decide what can be a candidate: active, of this reader, of this book, and not from a page after
   the reader's place. A note with a cosine below 0.63 is too far. This limit only removes notes. It is the
   same for each language, because the English text of the question is compared with the English text of the note.
   A second search finds a note that has no vector, for example a correction that was saved while the
   vectors were not available: it must share two words with the question. Each search has its own limit.
   A note rests while a newer statement about the same thing waits for the next run
   (`memory/fresh.py`). Only the words are compared, so this costs no call.
2. **Verdict.** The answer call (`answer_v5`) writes the answer from the passages first. Then it writes one
   line for each note: what the note is about, what the question is about, and YES or NO. The call reads
   the passages, so it knows that two descriptions are of the same scene. This costs no extra call.
3. **Check.** Only for a note with YES, a small second call reads the question, the cited lines, the answer
   and the note, and says YES or NO (`note_check_v1`). Most questions do not need this call.

The model reads the notes in the reader's own words and language. A question in Kannada or Hindi comes with
its machine translation, marked as such, because the translation often breaks a name.

One note at most is shown. When the check fails or takes more than 3 seconds, no note is shown. Only a
question about the reader's own words gives an error then, because "nothing is kept" would be wrong.

| Rule | Value |
| --- | --- |
| Wishes | At most 3 and 900 characters, always used: first for this session, then this book, then every book. Pinned ones have 3 more places and 600 characters |
| Candidates | 6. For a question about the reader's own words, the wishes too: at most 9 |
| Notes shown | At most 1. Zero is normal |
| "What did I ...?", "Have I ...?" | At most 3, and no limit on the place: the reader's own words are no spoiler. With "Only up to here" they are |

A limit on the similarity alone cannot do this. Two sentences about Alice are always alike: on the
development sets, a limit without wrong notes found 4 of 58 useful notes
([phase 6.1.1 report](phase-6-1-1-report.md)).

### In the answer

The answer model sees the notes, but the answer about the book cannot use them. The prompt asks for the
answer first, and the code refuses an answer that has the words of a note, a name that the passages do not
have, a statement about the reader, or no exact citation. After two refused replies, the answer is written
again without any note. The code shows the exact words that the reader once wrote or said, in a fixed frame:
*You noted: "..."*. No model writes a sentence about the reader.

### A question about the reader's own words

"What did I say about the lamp?" needs the reader's events, not the book. `memory/intent.py` decides this:

1. Plain rules look for signs of the reader's past in the question and its translation. No sign: the normal way, with no
   extra call.
2. With a sign, `memory/own_words.py` loads at most 8 earlier questions, notes, reflections and marked lines. One
   small call (`own_words_v1`) writes the question in English, names what it is about, and gives YES or NO for each of them.
3. Plain rules on the English question choose the source.

| Source | Answer |
| --- | --- |
| Own words | The quotations with their date and chapter, under a fixed sentence. There is no answer call |
| Both | The answer from the book, with the quotations next to it |
| Book | The normal answer |

A question can name a time: "yesterday", "last Sunday", "24 December", "in my last session". Plain rules
(`memory/when.py`) read it in the reader's time zone, from the moment when the reader spoke and not from the run of
Mitro. The search then looks only there, before anything is ranked, and the answer names the days when it finds
nothing: no other day takes their place. The time words are cut out before the small call, so "last Sunday" does not
become "the last note". A time that can be many days ("a few days ago", "on Sunday" on a Sunday, "3/4") gives a question
back, without a paid call. "When did I first ...?" also looks at the oldest words that name the thing.

When nothing fits, a fixed sentence says so. When the small call fails, the app gives an error for a question about own
words, and the normal answer for a question that is only about the book. The answer event keeps only the ids of the quoted
events. So words that the reader deletes or corrects later also leave the old answers.

What a reader can change or delete is in [Privacy](privacy.md).

## The companion

```mermaid
flowchart LR
  Place[Reading place] --> Scene[Last passages read]
  Mem[(Memories)] -->|nearest one, chosen by code| Words[Reader's own words]
  Scene -->|brief_v1, no notes| LLM[Chat model]
  LLM --> Check{Citations, script,<br/>names, length}
  Check -->|valid| Brief[Briefing]
  Check -->|two failures| Fixed[Fixed sentences only]
  Words --> Brief
  Fixed --> Brief
  Brief --> App[Today page]
  Brief --> TTS[Bulbul voice]
  Brief -->|only after linking| TG[Telegram]
  Reply[Text or voice reply] --> Way{Fixed rules}
  Way -->|ten minutes| Plan[Reading plan]
  Way -->|question| Answer[Normal answer path]
  Way -->|thought| Mem
  Way -->|story so far| Recap[A short text for each chapter read]
  Way -->|not today, stop| Off[Messages wait or end]
```

**Briefing.** One for each book, day, place and language, 20 to 35 seconds when it is spoken. It has the
place, the last scene, one remark of the reader, an open question or the progress, and a plan for
the reader's own minutes. The model writes only the scene and the question, and it does not see the
remark. The scene needs citations from passages that the reader has read. All other sentences
are plain code (`companion/assembly.py`).

The paid scene is kept in `briefing_scenes`, one row for each reader, book, place, language and
prompt version. A request claims the row before it calls the model, so two requests pay once. The
briefing around it is free: a new day, a corrected remark or a new time makes a new briefing from
the same scene. A remark or a question that was used rests for seven days. Without a scene (limit,
failure, or a second place on the same day) the briefing quotes the line at the place. The sound is
made only when the reader presses Listen, once for each briefing.

**Story so far.** One short text for each part of the book that the reader has read, only when they
ask for it. A part is a chapter, or a piece of a long one. The part with the reader's page ends at that
page. The model sees only the passages of its own part, and the checks are those of the briefing:
citations, script, names and length. A text is written once, kept in `chapter_recaps` and claimed like
a scene. One request writes at most eight new parts, the newest first (`companion/recap.py`).

**Plan.** The number of minutes becomes a number of words (180 a minute), and the stop is a paragraph
end that the reader sees as a line in the book. No model is used.

**Links between books.** An experiment. A list of human situations with sentence patterns finds read
sentences. The model answers one question about each passage alone, and does not know that a link is wanted.
The code compares the answers of two books and shows a fixed text. No word on the card is from a model. An
answer is stored in `connection_checks.answers`. See the [report](reports/phase-6-4/README.md).

**Messages.** Telegram needs a bot token. Without it the same functions are in the app. The link of a
chat uses a code that works once for ten minutes, and the person confirms the account in the chat.
A schedule asks every 15 minutes. `app.claim_messages` gives each reader and day to one run only. A
message that may have been sent is never sent again.

A reader gets one message a day at most, at the hour that they chose, and none in the three hours after
they read. `app.due_message` chooses the first line of this table that fits. For the last three lines,
`companion/messages.py` decides, because they need the words of the chapter.

| Message | When |
| --- | --- |
| `finished` | A book was finished in the last three days. Once for each book |
| `away` | The third, seventh and fourteenth day after the last reading. Then silence until the reader reads |
| `weekly` | Sunday, when the reader read in the last seven days |
| `almost` | The day after reading: ten minutes or less to the end of a chapter. Once for each chapter |
| `highlight` | The day after reading: words that the reader marked three weeks ago or more. Once a week |
| `briefing` | The day after reading, when nothing above fits |

**Streak and goals** (`companion/habits.py`). A reading day is a local day with a reading session, the
rule of the week row. The streak counts reading days in a row; today stays open until midnight. Each
7 days in a row give a freeze, at most 2, and a missed day uses one by itself. Today's goal is the
minutes of today against `daily_minutes`; the year goal is `companion_settings.yearly_books`.
Milestones are steps of the longest streak, of finished books and of hours. Nothing has its own table:
`GET /companion/habits` counts again from `reading_sessions` and `reading_progress`. When a streak of 2
days or more ends tonight, any message of the day gets one last line that says so. The reader shows a
short cheer when the streak grows or the goal is met (`components/reader/habit-cheer.tsx`).

Only the briefing calls a model. The others are fixed sentences around the title, the numbers and the
exact words of the book or the reader. `deliveries` keeps the kind and what it was about, so that
nothing comes twice. A pause (`companion_settings.paused_until`) holds back all of them.

A button of a message opens an address or sends a command, as if the reader had typed it.

The chat is about one book at a time: the open book that was read last, or the one that the reader chose
with `/books`. To read another book ends the choice. A message about another book moves the chat to that
book, so an answer to a message is always kept with the book of the message.

**Rights.** Work without a signed-in reader uses the role `companion_service`. It has no table
rights, only the functions that `tests/test_privacy_rules.py` lists. Two of them, `app.claim_deliveries` and `app.finish_delivery`, are only for
the code before the kinds of messages. A later migration can remove them.

## Events

Thirteen types, each with its own Pydantic model and `schema_version` 1.

| Author | Types |
| --- | --- |
| reader | BOOK_IMPORTED, QUESTION_ASKED, TRANSCRIPT_CORRECTED, PASSAGE_HIGHLIGHTED, ANNOTATION_CREATED, REFLECTION_RECORDED, PREFERENCE_STATED, MEMORY_CORRECTED |
| model | EXPLANATION_GENERATED, VOICE_TRANSCRIBED |
| system | READING_SESSION_STARTED, READING_SESSION_ENDED, READING_POSITION_UPDATED |

The database checks the author for each type. An event cannot be changed, only deleted by its
reader. An explanation is a statement of the model. It never means that the reader understood.

`profiles.is_synthetic` separates test accounts and guests with the sample. A reader cannot change it,
except that `POST /sample` sets it for a guest. `history_consent_at` is
set only when the reader agrees in Settings.

## Languages

A reader chooses one of 11 languages. They are the ones for which Sarvam has all four services that
Mitro needs: chat, speech to text, translation to English for the search, and a voice.

| Part | Where |
| --- | --- |
| Codes, names, scripts, voices, text sizes | `backend/mitro/languages/__init__.py` |
| The fixed sentences of one language | `TEXT` in `backend/mitro/languages/<code>.py` |
| Patterns for "how does it end", "not today", "ten minutes" and similar | `RULES` in the same file. English, Kannada and Hindi have theirs beside the code that uses them |
| The list in the web app | `web/lib/languages.ts` |
| The codes that the database accepts | Check constraints, widened in `20261228090000_more_languages.sql` |

To add a language, add a file with the same keys, a line in the registry, a line in the web list, a
font and a migration. `tests/test_languages.py` fails when a sentence, a rule or a code is missing.
Mitro uses the code `or` for Odia, and sends `od-IN` to Sarvam.

## Operation

**Headers** (`web/next.config.ts`). Each page has a content policy: scripts, requests and forms of other sites
do not work, and no site can show Mitro in a frame. The pages are static, so a nonce is not possible and the
policy allows inline scripts. `web/e2e/policy.mjs` tests it in a browser.

**Alerts** (`backend/mitro/alerts.py`). A crash writes the pattern of the route and the class of the error to
`server_errors`, for 14 days and at most 200 in one hour. `GET /status` makes a list of codes from this table and
from `model_calls`. The list is public, so it has no route, no number and nothing about a reader.
`.github/workflows/alerts.yml` reads it about every 15 minutes. It keeps one issue open while something is wrong.

```mermaid
flowchart LR
  Crash[A request crashes] --> Table[(server_errors)]
  Calls[(model_calls)] --> Status[GET /status: codes only]
  Table --> Status
  Look[GitHub Actions, about every 15 minutes] --> Status
  Look -->|something is wrong| Open[One open issue, with an email]
  Look -->|all is well| Close[The issue closes]
```

## Interface

The margin leads. A page has two columns (`web/lib/column.ts`): the words at the left, and their source
and tools at the right. On a phone, the right part stands below the words. In the reader, answers and
notes stand beside their passage, or in a sheet on a phone.

A selection of one to three words also has **Meaning**: a small card with the word in the reader's language
(`POST /books/{id}/words`). The logo stands on the screen until a page has its data, and then the whole page
shows. The light theme is the default, also on a device with a dark setting.

Each colour has one job. The book is dark ink, Mitro is peacock blue, and aqua belongs to the reader:
their place, their marks and the thing that they chose. Water is only on the landing page, on the
sign-in page and behind the open book on Today. A reader can stop its movement. The colours, the text
sizes and the one look of a chosen thing are in `web/app/globals.css`.

The aqua is Aqua Splash, PANTONE 14-4812, the Pantone colour of the year 2027. Its value for a screen
is `#85ced1`. Pantone's own pages did not open, so the value comes from public colour lists. All other
blue-green colours have the same hue.

The page on the landing page has an index at its edge, with one tab for each Indian language
(`web/components/example.tsx`). The tabs use a font with only the letters of the ten names, 13 KB.

Titles are in Eczar, and the controls and text of Mitro are in Mukta. The ten Indian scripts are in
Anek, from the makers of Mukta. The text of a book is in
Newsreader for English and in Tiro for the Indian scripts, or in Noto Serif where Tiro has no face.
