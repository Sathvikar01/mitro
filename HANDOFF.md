# Handoff

Read this page first. It tells you what the project is, where it stands, how to run it, and what to do
next. State on 2026-12-26, after phases 2.1 to 5.

## In one minute

Mitro is a reading app. You read a book in English and ask about it in Kannada, Hindi or
English, by voice or typing. The answer quotes the book and does not go past your page. Since phase
2 it also remembers what you said about the book, uses it in later answers, and shows you why. Since
phase 3 it starts the day with a short audio briefing, takes a spoken reply, and shows links between
two books that you read.

| | |
| --- | --- |
| Live app | https://mitro-reads.vercel.app |
| Phase 1: reading, questions, voice | Done and live |
| Phase 2: memory | Done and live |
| Phase 2.1: does memory harm answers? | Examined. [Report](docs/phase-2-1-report.md) |
| Phase 3: daily briefing, voice replies | Done in the app. Telegram is built, but no bot is connected |
| Phase 4: links between books | An experiment, reached from the Memory page. Phase 6.4 rebuilt it: [report](docs/reports/phase-6-4/README.md) |
| Phase 5: evaluation | Done with synthetic readers and AI judges. [Report](docs/evaluation-report.md) |
| Phase 6.1: memory quality | Measured on a sealed set. [Report](docs/phase-6-1-report.md) |
| Phase 6.1.1: better use of memory | Measured on a new sealed set. 90% use is not reached. [Report](docs/phase-6-1-1-report.md) |
| Phase 6.1 closure: questions about own words | A router and the reader's exact words. [Report](docs/phase-6-1-closure-report.md) |
| Largest open point | No real person has used the app in a complete, agreed session |

## Try it first

1. Open the live app and make an account.
2. Open *Alice's Adventures in Wonderland*. Read a little, then select words and choose **Ask**.
3. At the end of the chapter, write a thought in "What stays with you".
4. Leave the book, then open **Memory**. Your thought is there. Click "Why do you remember this?".
5. Go back to the book and ask "What did I say about ...?". The answer shows your exact words.
6. On the Memory page, correct it. Ask again. The old version is not used.
7. Open the library again. **Listen** plays today's briefing. Write "I only have ten minutes today".

## Which document has what

| Question | Document |
| --- | --- |
| How is it built, and why this way? | [docs/architecture.md](docs/architecture.md) |
| What was measured in phase 2? What is weak? | [docs/phase-2-report.md](docs/phase-2-report.md) |
| What can go wrong? | [docs/limitations.md](docs/limitations.md) |
| What is stored about a reader, and what does a deletion do? | [docs/privacy.md](docs/privacy.md) |
| Which requests does the API have? | [docs/api.md](docs/api.md) |
| Which files are in the evaluation set? | [backend/evals/memory/README.md](backend/evals/memory/README.md) |

## Where the code is

| Path | What it does |
| --- | --- |
| `backend/mitro/api.py` | All routes |
| `backend/mitro/ai/answers.py` | One question from start to end: route, search, memory, model, check |
| `backend/mitro/ai/validation.py` | What a reply of the model must obey |
| `backend/mitro/memory/dream.py` | Reads finished sessions, asks the model for proposals |
| `backend/mitro/memory/gate.py` | Fixed rules that accept or reject a proposal |
| `backend/mitro/memory/writer.py` | **The only code that writes memories** |
| `backend/mitro/memory/recall.py` | Finds the wishes and the closest notes for one question |
| `backend/mitro/memory/pick.py` | A small model call checks the notes that the answer call chose |
| `backend/mitro/memory/intent.py` | Is a question about the book, the reader's own words, or both? |
| `backend/mitro/memory/own_words.py` | Loads the reader's own events that may be shown |
| `backend/mitro/prompts/` | The prompts, each under 100 lines |
| `web/components/reader/` | The reader and the question panel |
| `web/app/memory/` | The Memory page |
| `supabase/migrations/` | The database, with row level security |

The path of a memory:

```text
reader's words -> dream.py proposes -> gate.py checks -> writer.py stores -> recall.py finds -> answers.py chooses -> pick.py checks -> answers.py shows
```

## Run it

The steps are in the [README](README.md#run-it-on-your-computer). You need these values. Ask the owner
of the project for them, and never put them in a commit.

| Name | For |
| --- | --- |
| `SARVAM_API_KEY` | All models |
| `DATABASE_URL` | The app. It signs in as `serene_api`, which has few rights |
| `ADMIN_DATABASE_URL` | Setup and live checks only. Never on Vercel |
| `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` and the `NEXT_PUBLIC_` ones | Sign-in |
| `SUPABASE_SECRET_KEY` | Live checks only: they make and delete test accounts. Set it in the shell, not in a file |

Test accounts have the mark `is_synthetic`, and the checks delete them.

`MEMORY_ENABLED=false` turns the memory off in answers.

## Change something

1. Make a branch from `main`.
2. Write a test that fails, then the change.
3. Run the tests. They need no key, and the models are mocked:

   ```bash
   cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest -q -n auto
   cd web && pnpm format && pnpm lint && pnpm typecheck && pnpm test && pnpm build
   ```

4. Open a pull request. GitHub runs the same checks.
5. When the database changes, add a new migration and run `supabase db push` **before** the deployment.
6. Deploy with `vercel deploy --prod`. A merge does not deploy by itself.
7. Run the live checks from `backend/`, for example
   `uv run python -m scripts.memory_check https://mitro-reads.vercel.app`. All of them are in the
   [README](README.md#test).

## Rules that keep the memory honest

Do not break these. Tests guard most of them.

- The model proposes. It never writes, and it never chooses what is deleted.
- Each memory names the reader's own events. An answer of the model is never evidence.
- A question is not a wish. A highlight does not mean that the reader understood.
- No level of knowledge, no personality, no health, faith or politics.
- A sentence about the reader stands in its own block, with a link to its memory.
- **Never tune with `scenarios.json`, `annotations.json`, `independent.json` or `final/final.json`.** They
  are frozen. Use `dev.json`, `relevance.json`, `interference.json` and `companion/dev.json`.
- A reminder shows the reader's exact words. No model may write it.
- `scripts/live_check.py`, `memory_eval` and `companion_eval` share one Sarvam limit: one at a time.

## Things that cost time

| Symptom | Cause |
| --- | --- |
| The model refuses calls during an evaluation | Sarvam allows about 60 chat calls a minute for the project. Run one live script at a time |
| A memory does not appear | Its session is still open. Close the book, then open Memory |
| Tests on Windows start slowly | The first run makes a local PostgreSQL. The next ones are fast |
| Next.js behaves in an unexpected way | This version is new. Its own guide is in `web/node_modules/next/dist/docs/` |

## What to do next

These need a person. The code is ready for each of them.

1. **Get real sessions.** Ask some people to read, and to agree on the History page. Then run
   `uv run python -m scripts.real_history` in `backend/`. [Steps](docs/plan.md#how-to-meet-the-last-criterion)
2. **Let speakers of Kannada and Hindi review** answers, briefings and test questions. The cases with a
   doubt are in [Limitations](docs/limitations.md#waiting-for-a-native-speaker).
3. **Replace the old Supabase keys** `anon` and `service_role`. [Steps](docs/key-rotation.md)
4. **Telegram:** make a bot with @BotFather and run `scripts/setup_telegram.py`. The steps are at its top.
5. **Password reset and address confirmation:** connect a mail service (SMTP) in Supabase.
6. **Hackathon:** [decisions and drafts](docs/submission.md), [demo](docs/demo.md).
