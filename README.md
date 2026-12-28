# Mitro

Read a book in English. Ask about it in English or in one of ten Indian languages, by voice or by
typing: Kannada, Hindi, Telugu, Tamil, Malayalam, Marathi, Bengali, Gujarati, Punjabi or Odia. The
answer stands in the margin and shows the words of the book that it cites. Mitro searches only the
part that you have read, and tries not to spoil the story. It keeps what you say about the book, and
shows you why. It makes mistakes: see [Limits](docs/limitations.md).

Each day it opens with a short audio briefing: where you stopped, what happened there, and something
you said yourself. Answer it by voice, for example "I only have ten minutes today", and it marks a stop
that fits.

**Live:** https://mitro-reads.vercel.app

![The home page: the book you read, and the briefing of the day](docs/screenshots/today.png)

![The reader](docs/screenshots/reader.png)

![The journal of what Mitro remembers](docs/screenshots/journal.png)

[The design and its reasons](docs/design/DESIGN.md)

## Documents

**New here? Read [HANDOFF.md](HANDOFF.md) first.**

| Document | Content |
| --- | --- |
| [Evaluation of phases 3 to 5](docs/evaluation-report.md) | Briefings, Kannada answers, spoilers, links: raw counts and failures |
| [Phase 2.1 report](docs/phase-2-1-report.md) | Does memory harm answers? Cause, comparison, limits |
| [Experiment log](docs/experiments.md) | What was tried, kept and rejected |
| [Phase 2 report](docs/phase-2-report.md) | Memory: evaluation, live results, cost, defects, blockers |
| [Phase 1 report](docs/phase-1-report.md) | Reading and questions: tests, live results, cost, latency, defects |
| [Audit](docs/audit.md) | Mitro reuse, Sarvam facts, book rights, hackathon rules |
| [Plan](docs/plan.md) | Implementation plan and acceptance criteria with their state |
| [Architecture](docs/architecture.md) | Diagram, decisions, spoiler boundary, events |
| [API](docs/api.md), [Companion API](docs/companion-api.md) | Every endpoint |
| [Prompt pack](backend/mitro/prompts/README.md) | Versioned prompts and their rules |
| [Limitations](docs/limitations.md) | What does not work, or not well enough |
| [Demo](docs/demo.md), [Submission drafts](docs/submission.md) | Walkthrough with a scripted reader, texts for the hackathon |
| [Key rotation](docs/key-rotation.md) | How to replace the old Supabase keys |
| [Privacy](docs/privacy.md) | What is stored, and what a correction or deletion does |
| [Phase 2 readiness](docs/phase-2-readiness.md) | Written at the end of phase 1 |

## Structure

| Path | Content |
| --- | --- |
| `web/` | Next.js, TypeScript, Tailwind CSS, shadcn/ui |
| `backend/` | FastAPI, Pydantic, psycopg. One modular application |
| `supabase/` | Database migrations and project settings |
| `demo-books/` | Two public domain books, ready to load |

## Run it on your computer

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24 with pnpm, a Supabase project,
the Supabase CLI and a Sarvam API key.

1. Copy `.env.example` to `.env` and `web/.env.example` to `web/.env.local`. Fill in the values.
2. Apply the settings and the database:

   ```bash
   supabase config push --project-ref <project-ref>
   supabase db push
   cd backend && uv sync
   uv run python -m scripts.setup_database
   uv run python -m scripts.seed_shared_books
   ```

3. Start the two parts:

   ```bash
   cd backend && uv run python -m mitro      # http://127.0.0.1:8000/api/v1/docs
   cd web && pnpm install && pnpm dev               # http://localhost:3000
   ```

4. Optional: the Telegram bot. The four values and the steps are at the top of
   `backend/scripts/run_telegram.py`. It needs no public address:

   ```bash
   cd backend && uv run python -m scripts.run_telegram
   ```

## Test

| Command | What it checks |
| --- | --- |
| `cd backend && uv run pytest -q -n auto` | Behaviour with **mocked** Sarvam services and a real PostgreSQL |
| `cd web && pnpm test` | Text offsets, margin layout, saving of the place, history list, memory list |
| `cd backend && uv run python -m scripts.live_check [url]` | **Live** Sarvam calls: voice loop, translation, search, spoilers. About ₹1.60 |
| `cd backend && uv run python -m scripts.isolation_check <url>` | Another reader cannot reach your data |
| `cd backend && EVIDENCE_REPORT=<file> uv run pytest tests/test_evidence.py` | Which memories reach the search, the prompt and the reader, with sizes and times. No paid call. `python -m scripts.evidence_report <before> <after>` compares two runs |
| `cd backend && uv run python -m scripts.memory_check [url]` | **Live** memory: two sessions, correction, stop, delete, another reader. About ₹0.10 |
| `cd backend && uv run python -m scripts.memory_eval dev <file>` | **Live** memory quality on the `dev` or the `frozen` scenarios. About ₹0.50, see [the set](backend/evals/memory/README.md) |
| `cd backend && uv run python -m scripts.companion_eval dev <file> [quiet]` | **Live** briefings, Kannada questions, spoilers and links on the `dev` cases. The final set costs about ₹12 |
| `bash web/e2e/mock/start.sh`, then `node web/e2e/journeys.mjs <url>` | Every journey in a real browser at five widths, with a **mocked** backend. Free |
| `E2E_ACCOUNT=<json> node web/e2e/walk.mjs <url> <wav>` | The app in a real browser against live services. About ₹1. `briefing.mjs` does the same for the briefing. Both are not yet updated for the new pages |

The live scripts make a synthetic account, mark it as synthetic, and delete it at the end.

## Deploy

Vercel deploys each new commit on `main`: a merge changes the live app. `vercel deploy --prod` does the
same by hand. Both build the two parts as one Vercel project with Services (Beta), see `vercel.json`. Run
`supabase db push` **before** the merge when there is a new migration.
For Telegram, follow the four steps at the top of `backend/scripts/setup_telegram.py`: the token, `secrets`, a deployment, `start`. The project needs `SARVAM_API_KEY`, `DATABASE_URL`, `SUPABASE_URL`,
`NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`.
