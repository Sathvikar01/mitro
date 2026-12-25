# Architecture

One web application and one Python application, deployed together. There are no background workers,
no queues and no agents. The optional Telegram messages use one database schedule.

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
    A->>S: translate the question to English, embed it
    A->>D: full-text and vector search, only up to the reader's place
  end
  A->>D: at most five memories of this reader that belong to the question
  A->>S: Sarvam-105B, one generation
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
| Consolidation in a request, no scheduled job | One start per session is enough, and there is no worker to run or watch |
| One table `memories` with closed versions | A correction points to the version before it. A closed row stops old evidence from bringing the claim back |
| Table `model_calls` beside `reader_events` | Cost and latency are not part of a reader's history. It holds no text of the reader |
| The device keeps the reader's place until the server confirms it | A slow or lost connection does not lose the place. The server ignores a repeated save |
| Audio is made on request and not stored | Speech is the most expensive part. A voice question plays at once, a typed question waits for a click |
| Vercel Services (Beta) | Web and API ship as one version on one address, so there is no CORS and no version difference |

## The spoiler boundary

`reading_progress` has two values. `current_seq` is where the reader is. `furthest_seq` is how far
the reader has read. A jump through the chapter list moves only the first one. The reader can say "I
have read up to here".

1. Retrieval uses only passages up to `furthest_seq`. Selected words are always allowed.
2. Fixed patterns in three languages decline questions such as "how does it end" without a model.
3. The prompt forbids remembered knowledge and hints.
4. Every quote must exist in a permitted passage.
5. A name that the book uses only later stops the answer. One correction follows, then an error.

These steps make spoilers rare. They do not make them impossible: the model has read famous books,
and a spoiler without a new name passes step 5.

## Memory

The model proposes, fixed rules decide, and one component writes. This is the idea of
[Serene](https://github.com/anantamlab/Serene). No code of it is used, because it has no licence.

```mermaid
flowchart TD
  E[Reader events of finished sessions] --> D[Dream: one Sarvam call for up to 24 events]
  D --> P[Proposals: add, update, retract]
  W[Wish in the reader's own words, answer language] --> V
  P --> V{Gate: fixed rules}
  V -->|passes| S[Single writer]
  V -->|fails| X[(memory_proposals: reason code, no text)]
  S --> M[(memories)]
  M --> Q[Recall for one question]
  Q --> A[Answer with notes that name their memory]
  M --> C[Memory page]
  C -->|correct, stop using, delete| S
```

| Kind | Content | Example |
| --- | --- | --- |
| episodic | What the reader did or asked, one time | Asked why Alice was bored |
| semantic | A thought that the reader stated | Thinks that the Rabbit is afraid of the Duchess |
| preference | A wish that the reader stated, in the reader's own words | Please keep the answers short |

Progress, language and place stay ordinary application state. The system does not keep a level of
knowledge, a personality, a habit or a sensitive attribute.

### When it runs

The browser asks for it when a session starts and when the Memory page opens. It reads events of
closed sessions, and wishes at once. No scheduled job is needed: a reader who does not come back
does not need new memories.

1. **Claim.** One transaction with a lock for this reader takes the next events and opens a run. A
   second request finds the open run and stops. It does not pay for a model call.
2. **Propose.** One call, outside a transaction. Text of the reader is shown as quoted data. Answers
   of the model are not in the input at all.
3. **Check and commit.** One transaction writes the memories, the outcome of each proposal and the
   checkpoint. When it fails, nothing is written and the events stay unread.

After three failures in a row the system waits six hours before it pays again. A run that is older
than three minutes was cut off, and another one can take its place.

### What the gate checks

| Rule | Reason codes |
| --- | --- |
| Layout and size | `bad_action`, `bad_kind`, `bad_length`, `too_many`, `not_english` |
| The event exists, belongs to the reader and is in this batch | `unknown_event` |
| Each quote is in the event, and the event has the reader's own words | `quote_not_in_evidence`, `no_reader_words` |
| Only a reflection, a note or a stated wish proves a wish or takes a memory back | `not_a_statement` |
| A question alone is always episodic, whatever kind the model gave | changed, not rejected |
| No judgement about the reader, and no taste that the reader did not state | `forbidden_inference`, `first_person` |
| No order to the assistant from a book or a note | `instruction` |
| The memory that changes is active, belongs to the reader and is still the version that the model saw | `unknown_memory`, `stale_revision` |
| Words that the reader wrote are not changed by the model | `reader_wrote_it` |
| A corrected memory changes only because of words that the reader wrote after the correction | `older_than_correction` |
| No second copy, and nothing that the reader closed before | `duplicate`, `already_closed`, `no_change` |
| No name from a later page | `unread_name` |

A wish is copied from the event. The model only points to it. The database checks owner, evidence
and status again, and only the role `memory_writer` can write. These rules prove where a memory
comes from. They do not prove that its sentence is right, see the
[evaluation](phase-2-report.md#frozen-evaluation).

### Recall

Fixed filters come first: active, this reader, this book or no book, no evidence after the reader's
place. A **wish** is about the form of the answers ("use an example", "two sentences"). It applies to
every answer. A **taste** ("the Mouse is my favourite") is not a wish: like every other memory, it
must belong to the question. `is_wish` in `memory/recall.py` makes this choice with word lists.

The score of a memory is the sum of three parts:

- the cosine similarity of question and memory,
- its nearness to the scene: how much closer the memory is to the three passages that fit the question
  best than to the average passage that the reader has read,
- 0.04 for each word that the question and the memory share, at most three. Words of the book title
  do not count.

| Step | Value |
| --- | --- |
| Wishes | At most 3, always used |
| Other memories | Score of 0.82 or more |
| Without vectors for the passages | Similarity plus 0.06 for each shared word: 0.72, or 0.78 when no word is shared |
| Distance from the best one | At most 0.03 |
| All together | At most 5 memories and 900 characters. Zero is normal |
| "What did I ...?", "Have I ...?" | No limit on the score or the place: the reader's own words are no spoiler |

There is no extra model call. How the limit was chosen, and where it is not better than the old one,
is in the [phase 2.1 report](phase-2-1-report.md#relevance-limit).

### In the answer

The model gets the passages and the few memories in separate parts of the prompt. It never writes a
sentence about the reader. When a memory fits, it names only the reference of the memory. The code
then shows the exact words that the reader once wrote or said, in a fixed frame: *You noted: "..."*.
So a reminder cannot be translated wrongly, made stronger, or mixed with the book. A sentence of the
answer that repeats a memory, or that speaks about the reader, is refused. A wrong thought of the
reader stays a quotation of the reader, and the answer beside it comes from the book.

When the reader asks for their own words, the quotations are the answer. Without a memory, a fixed
sentence says that nothing is known. Each quotation links to its memory and its evidence.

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
  Brief --> App[Library page]
  Brief --> TTS[Bulbul voice]
  Brief -->|only after linking| TG[Telegram]
  Reply[Text or voice reply] --> Way{Fixed rules}
  Way -->|ten minutes| Plan[Reading plan]
  Way -->|question| Answer[Normal answer path]
  Way -->|thought| Mem
  Way -->|stop| Off[Messages off]
```

**Briefing.** One for each day, place and language. It has at most five parts: the place, two sentences
about the last scene, one remark of the reader, an open question, and the time to the end of the
chapter. The model writes only the scene and the question, and it does not see the remark. Each
scene sentence needs a citation from a passage that the reader has read. Time and place are
computed. When two replies fail, the briefing has only the fixed sentences.

**Plan.** The number of minutes becomes a number of words (180 a minute), and the stop is a paragraph
end that the reader sees as a line in the book. No model is used.

**Links between books.** The database finds the nearest pairs of read passages in two books. The model
suggests one shared idea. A second question checks that both passages show it. Often no idea passes, and
nothing is shown. The idea itself is only a filter. The reader does not see it, because judges found
invented content in it. The page keeps three things apart: the words of the books, the words of the
reader, and the guess of Serene that the two belong together. A link can be dismissed.

**Messages.** Telegram needs a bot token. Without it the same functions are in the app. The link of a
chat uses a code that works once for ten minutes, and the person confirms the account in the chat.
`app.claim_deliveries` gives each reader and day to one run only. A message that may have been
sent is never sent again. After four messages without reading, the messages stop.

**Rights.** Work without a signed-in reader uses the role `companion_service`. It has no table
rights, only six functions.

## Events

Thirteen types, each with its own Pydantic model and `schema_version` 1.

| Author | Types |
| --- | --- |
| reader | BOOK_IMPORTED, QUESTION_ASKED, TRANSCRIPT_CORRECTED, PASSAGE_HIGHLIGHTED, ANNOTATION_CREATED, REFLECTION_RECORDED, PREFERENCE_STATED, MEMORY_CORRECTED |
| model | EXPLANATION_GENERATED, VOICE_TRANSCRIBED |
| system | READING_SESSION_STARTED, READING_SESSION_ENDED, READING_POSITION_UPDATED |

The database checks the author for each type. An event cannot be changed, only deleted by its
reader. An explanation is a statement of the model. It never means that the reader understood.

`profiles.is_synthetic` separates test accounts. A reader cannot change it. `history_consent_at` is
set only when the reader agrees on the History page.

## Interface

Three voices have three inks. The book is dark ink, Serene is peacock blue, and the marks of the
reader are turmeric yellow. Answers and notes stand in the margin beside their passage, or in a
sheet on a phone. The typefaces are Tiro and Anek, two Indian families that cover Latin, Kannada and
Devanagari.
