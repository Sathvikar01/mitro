# Architecture

One web application and one Python application, deployed together. There are no background workers,
no queues and no agents.

```mermaid
flowchart LR
  subgraph Browser
    UI[Reader, Library, History]
    Mic[Microphone, 28 s at most]
  end
  subgraph Vercel["Vercel, Mumbai"]
    Web[web: Next.js]
    subgraph API["api: FastAPI"]
      Reading[reading: books, place, highlights, history]
      Ingest[ingestion: EPUB, PDF, text]
      AI[ai: route, retrieve, answer, check]
      Events[events: validate and record]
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
  A->>S: Sarvam-105B, one generation
  A->>A: check layout, language, quotes and names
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

## Events

Twelve types, each with its own Pydantic model and `schema_version` 1.

| Author | Types |
| --- | --- |
| reader | BOOK_IMPORTED, QUESTION_ASKED, TRANSCRIPT_CORRECTED, PASSAGE_HIGHLIGHTED, ANNOTATION_CREATED, REFLECTION_RECORDED, PREFERENCE_STATED |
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
