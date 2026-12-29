<div align="center">

<img src="web/app/icon.svg" width="88" alt="The logo of Mitro: an open book">

# Mitro

**Read in English. Ask in your language.**

A reading companion that answers from the pages you have read, remembers what you said,<br>
and helps you come back to your book.

[![Live](https://img.shields.io/badge/Live-mitro--reads.vercel.app-163d3e?logo=vercel&logoColor=white)](https://mitro-reads.vercel.app)
[![CI](https://img.shields.io/github/actions/workflow/status/anantamlab/mitro/ci.yml?branch=main&label=CI&logo=githubactions&logoColor=white)](https://github.com/anantamlab/mitro/actions/workflows/ci.yml)
[![Live check](https://img.shields.io/github/actions/workflow/status/anantamlab/mitro/alerts.yml?label=Live%20check&logo=githubactions&logoColor=white)](https://github.com/anantamlab/mitro/actions/workflows/alerts.yml)

![Sarvam AI](https://img.shields.io/badge/Sarvam_AI-5_models-85ced1)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React-19-20232A?logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?logo=tailwindcss&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Python_3.12-009688?logo=fastapi&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-PostgreSQL-3FCF8E?logo=supabase&logoColor=white)

[**Open the app**](https://mitro-reads.vercel.app) ·
[Features](#what-it-does) ·
[How it works](#how-it-works) ·
[Run it](#run-it-on-your-computer) ·
[Documents](#documents) ·
[Limits](docs/limitations.md)

<a href="https://mitro-reads.vercel.app"><img src="docs/screenshots/landing.png" width="900" alt="The first page of Mitro: a passage of Alice in Wonderland, and a question about it with its answer in Kannada"></a>

</div>

> [!TIP]
> You need no account. Open [the app](https://mitro-reads.vercel.app) and press **Start reading**, or press
> **Try the sample** to see Mitro with a scripted reading history.

## What it does

Many people in India read English books but think in another language. They stop at a hard page, and
after a week they do not come back. Mitro helps at both moments.

| | |
| --- | --- |
| 🎙️ **Ask by voice or text** | In English, or in Kannada, Hindi, Telugu, Tamil, Malayalam, Marathi, Bengali, Gujarati, Punjabi or Odia |
| 📖 **See the proof** | Each answer about the book shows the words that it comes from. Press them to go to the line |
| 🤫 **Few spoilers** | Mitro searches only the part that you have read, and checks the answer before it shows it |
| 🔤 **Understand a word** | Select one to three words to get the meaning in your language, and hear the English word |
| ☀️ **Come back each day** | A short audio briefing: where you stopped, what happened there, and something you said |
| ⏱️ **Read in the time you have** | Choose 5, 10 or 15 minutes, and Mitro marks a stop that fits |
| 🔥 **Keep a habit** | A streak with freezes, a goal for the day, a goal for the year, and milestones |
| 🧠 **Decide what it remembers** | The journal shows each memory and its source. Correct it, stop using it, or delete it |

### See it

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/reader.png" alt="The reader: an answer in Kannada stands beside the marked words of the book">
      <br><b>Ask beside the page.</b> The answer stands in the margin, with its words from the book.
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/today.png" alt="The Today page: the book, the briefing, the streak and the goals">
      <br><b>Come back to your place.</b> The briefing, the plan of the day, the streak and the goals.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/journal.png" alt="The journal: how a view of the reader changed, with the source of each thought">
      <br><b>See what Mitro noticed.</b> A view that changed, in your own words, with the source.
    </td>
    <td width="50%" valign="top" align="center">
      <img src="docs/screenshots/today-phone.png" width="230" alt="The Today page on a phone">
      <br><b>Use it on a phone.</b> The same pages, with the tools near your thumb.
    </td>
  </tr>
</table>

<sub>These pictures show the real app with sample data.</sub>

## How it works

One web app and one Python API ship together. Sarvam does the language work, and PostgreSQL protects the
data of each reader with row level security.

```mermaid
flowchart LR
  R([Reader]) --> Web

  subgraph Vercel["Vercel, Mumbai"]
    Web["Web app<br/>Next.js"] --> API["API<br/>FastAPI"]
  end

  subgraph Supabase["Supabase, Mumbai"]
    Auth["Sign-in"]
    DB[("PostgreSQL<br/>row level security")]
    Clock["Schedule<br/>every 15 minutes"]
  end

  subgraph Sarvam["Sarvam AI"]
    STT["Saaras v4<br/>speech to text"]
    LLM["Sarvam-105B<br/>answers"]
    TTS["Bulbul v4 Flash<br/>voice"]
    TR["Mayura<br/>translation"]
    EM["EmbeddingGemma 2<br/>search"]
  end

  Web --> Auth
  API --> DB
  API --> STT & LLM & TTS & TR & EM
  Clock --> API

  classDef mitro fill:#85ced1,stroke:#163d3e,color:#163d3e
  classDef data fill:#e6f3f3,stroke:#163d3e,color:#163d3e
  classDef model fill:#163d3e,stroke:#85ced1,color:#f5f8f8
  class Web,API mitro
  class Auth,DB,Clock data
  class STT,LLM,TTS,TR,EM model
```

### From a question to an answer

```mermaid
flowchart TD
  Q["A question, by voice or text"] --> T["Speech to text<br/>the reader can correct it"]
  T --> S{"Asks for the end<br/>of the story?"}
  S -->|yes| N["A fixed sentence:<br/>no spoiler"]
  S -->|no| F["Find passages<br/>only up to the furthest page read"]
  F --> G["Sarvam-105B writes an answer<br/>with quotations"]
  G --> C{"Are the quotations in the book?<br/>Are the names known?<br/>Is each sentence shown there?"}
  C -->|no, one time| G
  C -->|yes| A["The answer in the margin,<br/>with its source"]
  C -->|still no| E["No answer,<br/>and a clear message"]
  A --> V["Listen to it"]
```

<details>
<summary><b>How memory works</b>: the model proposes, fixed rules decide</summary>

<br>

```mermaid
flowchart LR
  W["The reader's own words"] --> P["The model proposes<br/>a memory"]
  P --> K{"Fixed rules, and a second<br/>look at the words"}
  K -->|pass| M[("Memories")]
  K -->|fail| X["Not kept"]
  M --> B["Briefing"]
  M --> A["Beside an answer"]
  M --> J["Journal"]
  J -->|"correct, stop using, delete"| M
```

- Each memory names the words of the reader that it comes from. An answer of the model is never proof.
- No model writes a reminder. It is the exact words of the reader, or nothing.
- Mitro keeps no level of knowledge, no personality, no health, faith or politics.
- When the reader is away, a schedule reads their new words and looks for links. Settings can turn this off.

More: [Memory](docs/architecture.md#memory), [Living memory](docs/living-memory.md), [Privacy](docs/privacy.md).

</details>

<details>
<summary><b>Which Sarvam model does what</b></summary>

<br>

| Model | Use |
| --- | --- |
| `sarvam-105b-conversations` | Answers with quotations, meanings of words, briefings, proposals for memory |
| `saaras:v4` | Voice questions and voice replies |
| `bulbul:v4-flash` | Spoken answers and the daily briefing |
| `mayura:v1` | Turns a question in an Indian language into an English search |
| `embeddinggemma-2` | Finds passages and memories |

</details>

<details>
<summary><b>What we measured, with the failures</b></summary>

<br>

All readers in these tests are invented, and most judges are AI models. **No real reader and no native speaker has
checked the results yet.**

| Question | Result |
| --- | --- |
| Is a fact of the reader remembered? | 165 of 170 expected facts |
| Is a useful note shown with an answer? | 104 of 187 questions. This is the weakest part |
| Is a wrong note shown? | 4 of 117 questions where none belongs |
| Does the check find a sentence without proof? | It missed 15 of 81, and refused 8 of 291 good ones |

More: [Limitations](docs/limitations.md), [Evaluation](docs/evaluation-report.md), [Memory report](docs/phase-6-1-1-report.md).

</details>

## Run it on your computer

### Look at it without keys and without cost

You need Node 24 with pnpm. This starts the real pages with sample data:

```bash
cd web && pnpm install && cd ..
bash web/e2e/mock/start.sh      # http://127.0.0.1:3010
```

Sign in as `reader@example.test` with the password `long-enough`.

### Run all of it

<details>
<summary>You need Python 3.12 with <a href="https://docs.astral.sh/uv/">uv</a>, Node 24 with pnpm, a Supabase project, the Supabase CLI and a Sarvam API key</summary>

<br>

1. Copy `.env.example` to `.env` and `web/.env.example` to `web/.env.local`. Fill in the values.
2. Apply the settings and the database:

   ```bash
   supabase config push --project-ref <project-ref>
   supabase db push
   cd backend && uv sync
   uv run python -m scripts.setup_database
   uv run python -m scripts.seed_shared_books
   ```

3. Start the two parts, each in its own terminal:

   ```bash
   cd backend && uv run python -m mitro      # http://127.0.0.1:8000/api/v1/docs
   cd web && pnpm install && pnpm dev        # http://localhost:3000
   ```

4. Optional: the Telegram bot. The four values and the steps are at the top of
   `backend/scripts/run_telegram.py`. It needs no public address:

   ```bash
   cd backend && uv run python -m scripts.run_telegram
   ```

</details>

## Test

```bash
cd backend && uv run pytest -q -n auto      # mocked Sarvam services, real PostgreSQL
cd web && pnpm lint && pnpm typecheck && pnpm test && pnpm build
```

<details>
<summary><b>All checks</b>, also those that cost money</summary>

<br>

| Command | What it checks | Cost |
| --- | --- | --- |
| `bash web/e2e/mock/start.sh`, then `node web/e2e/journeys.mjs <url>` | Every journey in a real browser at five widths, with a **mocked** backend | Free |
| `node web/e2e/policy.mjs <url>` | The security headers stop scripts, requests and frames of other sites | Free |
| `cd backend && EVIDENCE_REPORT=<file> uv run pytest tests/test_evidence.py` | Which memories reach the search, the prompt and the reader. `python -m scripts.evidence_report <before> <after>` compares two runs | Free |
| `cd backend && uv run python -m scripts.isolation_check <url>` | Another reader cannot reach your data | Free |
| `cd backend && uv run python -m scripts.live_check [url]` | **Live** Sarvam calls: voice loop, translation, search, spoilers | About ₹1.60 |
| `cd backend && uv run python -m scripts.memory_check [url]` | **Live** memory: two sessions, correction, stop, delete, another reader | About ₹0.10 |
| `cd backend && uv run python -m scripts.memory_eval dev <file>` | **Live** memory quality on the `dev` or the `frozen` scenarios, see [the set](backend/evals/memory/README.md) | About ₹0.50 |
| `cd backend && uv run python -m scripts.companion_eval dev <file> [quiet]` | **Live** briefings, Kannada questions, spoilers and links | The final set: about ₹12 |
| `E2E_ACCOUNT=<json> node web/e2e/walk.mjs <url> <wav>` | The app against live services. `briefing.mjs` does the same for the briefing. Both are not yet updated for the new pages | About ₹1 |

The live scripts make a synthetic account, mark it as synthetic, and delete it at the end.

</details>

## Deploy

```mermaid
flowchart LR
  PR["Pull request"] --> CI{"GitHub Actions"}
  CI -->|green| DB["supabase db push<br/>when there is a migration"]
  DB --> Merge["Merge to main"]
  Merge --> Live["Vercel deploys<br/>the live app"]
  Live --> Look["A check about<br/>every 15 minutes"]
  Look -->|problem| Issue["One open issue"]
```

> [!WARNING]
> A merge to `main` changes the live app. Run `supabase db push` **before** the merge when there is a new migration.

<details>
<summary><b>Settings, Telegram and alerts</b></summary>

<br>

- **Settings:** the project needs `SARVAM_API_KEY`, `DATABASE_URL`, `SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_URL` and
  `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`. Both parts are one Vercel project with Services (Beta), see `vercel.json`.
- **By hand:** `vercel deploy --prod` does the same as a merge.
- **Schedule and Telegram:** follow the steps at the top of `backend/scripts/setup_telegram.py`. The same script can
  install only the schedule, without a bot.
- **Alerts:** `.github/workflows/alerts.yml` reads `GET /api/v1/status`. The repository variable `ALERT_ASSIGNEE` names
  the person who gets the issue. See [Operation](docs/architecture.md#operation).

</details>

## Documents

| Start here | Content |
| --- | --- |
| [Architecture](docs/architecture.md) | Diagrams, decisions, the spoiler boundary, memory, the interface |
| [Limitations](docs/limitations.md) | What does not work, or not well enough |
| [Privacy](docs/privacy.md) | What is stored, and what a correction or a deletion does |
| [API](docs/api.md) and [Companion API](docs/companion-api.md) | Every endpoint |
| [Demo](docs/demo.md) | A walkthrough of three minutes |

<details>
<summary><b>Reports and other documents</b></summary>

<br>

| Document | Content |
| --- | --- |
| [Living memory](docs/living-memory.md) | Dreams, moments, and how a thought changed |
| [Memory search](docs/source-recall.md) and [latest tests](docs/recall-follow-up.md) | Evidence retrieval, changes of mind, cost and release decision |
| [Evaluation of phases 3 to 5](docs/evaluation-report.md) | Briefings, Kannada answers, spoilers, links: raw counts and failures |
| [Phase 2.1 report](docs/phase-2-1-report.md) | Does memory harm answers? Cause, comparison, limits |
| [Experiment log](docs/experiments.md) | What was tried, kept and rejected |
| [Prompt pack](backend/mitro/prompts/README.md) | Versioned prompts and their rules |
| [Audit](docs/audit.md) | Earlier work, Sarvam facts, book rights, hackathon rules |
| [Submission drafts](docs/submission.md) | Texts for the hackathon |
| [Key rotation](docs/key-rotation.md) | How to replace the old Supabase keys |

</details>

<details>
<summary><b>Where the code is</b></summary>

<br>

| Path | Content |
| --- | --- |
| `web/` | Next.js, TypeScript, Tailwind CSS, shadcn/ui |
| `backend/` | FastAPI, Pydantic, psycopg. One modular application |
| `supabase/` | Database migrations and project settings |
| `demo-books/` | Two public domain books, ready to load |

</details>

<div align="center">
<br>

Made for the Sarvam Year-End Hackathon. Mitro makes mistakes: see [Limits](docs/limitations.md).

[**Start to read**](https://mitro-reads.vercel.app)

</div>
