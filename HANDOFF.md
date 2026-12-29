# Handoff

Read this page first. It tells you what the project is, where it stands, how to run it, and what to do
next. State on 2026-12-28, after the second change of the design.

## In one minute

Mitro is a reading app. You read a book in English and ask about it in English or in one of ten
Indian languages, by voice or typing. The answer quotes the book and does not go past your page. Since phase
2 it also remembers what you said about the book, uses it in later answers, and shows you why. Since
phase 3 it starts the day with a short audio briefing, takes a spoken reply, and shows links between
two books that you read.

| | |
| --- | --- |
| Live app | https://mitro-reads.vercel.app |
| Phase 1: reading, questions, voice | Done and live |
| Phase 2: memory | Done and live |
| Phase 2.1: does memory harm answers? | Examined. [Report](docs/phase-2-1-report.md) |
| Phase 3: daily briefing, voice replies | Done in the app. Telegram works with a real bot on one computer. The live app has no bot token |
| Phase 4: links between books | An experiment, reached from the Memory page. Phase 6.4 rebuilt it: [report](docs/reports/phase-6-4/README.md) |
| Phase 5: evaluation | Done with synthetic readers and AI judges. [Report](docs/evaluation-report.md) |
| Phase 6.1: memory quality | Measured on a sealed set. [Report](docs/phase-6-1-report.md) |
| Phase 6.1.1: better use of memory | Measured on a new sealed set. 90% use is not reached. [Report](docs/phase-6-1-1-report.md) |
| Phase 6.1 closure: questions about own words | A router and the reader's exact words. [Report](docs/phase-6-1-closure-report.md) |
| Phase 6.2: languages and streamed speech | **Not in `main`.** The language gate failed: 171 of 252, limit 179. See "Open work" |
| Phase 6.3: a briefing that brings the reader back | Done and live. [Report](docs/reports/phase-6-3/README.md) |
| Phase 7: run control of answers | In `main`. [Decisions](docs/architecture.md#decisions) |
| Phase 9: new design | In `main`. Changed again on 2026-12-28. [Interface](docs/architecture.md#interface) |
| Messages that bring a reader back, and the story so far | Built with a mocked bot and a mocked model. [Which message comes when](docs/architecture.md#the-companion) |
| Largest open point | No real person has used the app in a complete, agreed session |

**A merge to `main` changes the live app.** Vercel deploys each new commit on `main`. Before you merge, do
the steps in [Before a merge](#before-a-merge).

## Try it first

1. Open the live app and start to read. You need no account. To add your own book, make one.
2. Open *Alice's Adventures in Wonderland*. Read a little, then select words and choose **Ask**.
3. At the end of the chapter, write a thought in "What stays with you".
4. Leave the book, then open **Journal**. Your thought is there. Choose **Source and changes**.
5. Go back to the book and ask "What did I say about ...?". The answer shows your exact words.
6. In the same place, choose **Correct**. Ask again. The old version is not used.
7. Open **Today**. **Listen to your briefing** plays it. Write "I only have ten minutes today".

These steps are for the new design. To see it without keys and without cost, run it with mocked data:
`bash web/e2e/mock/start.sh`, then open http://127.0.0.1:3010 and sign in as `reader@example.test` with
the password `long-enough`.

## Which document has what

| Question | Document |
| --- | --- |
| How is it built, and why this way? | [docs/architecture.md](docs/architecture.md) |
| What was measured, and what is weak? | [docs/evaluation-report.md](docs/evaluation-report.md), [docs/experiments.md](docs/experiments.md) |
| What can go wrong? | [docs/limitations.md](docs/limitations.md) |
| What is stored about a reader, and what does a deletion do? | [docs/privacy.md](docs/privacy.md) |
| Which requests does the API have? | [docs/api.md](docs/api.md) |
| What are the rules of the design? | [docs/architecture.md](docs/architecture.md#interface), and the comments in `web/app/globals.css` |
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
| `web/app/today/`, `web/app/library/` | The home page after sign-in, and the shelf with the import |
| `web/app/memory/` | The Memory page |
| `web/app/globals.css` | The colours, type sizes and motion of the design |
| `web/e2e/mock/` | A mocked API and sign-in service, for browser tests and pictures. `handler.mjs` is the service, `server.mjs` starts it on your computer |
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

`MEMORY_REVIEW_ENABLED=false` turns off paid work: after the words of a session are read, two calls compare
the memories of earlier sessions, and two more those of different books. It only stores suggestions.

`python -m scripts.setup_telegram schedule-secret`, a deployment, and `schedule` turn on the call every 15
minutes that reads the words of readers who left. It needs no bot. With a bot, `start` does it too.

## Change something

1. Make a branch from `main`.
2. Write a test that fails, then the change.
3. Run the tests. They need no key, and the models are mocked:

   ```bash
   cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest -q -n auto
   cd web && pnpm format && pnpm lint && pnpm typecheck && pnpm test && pnpm build
   ```

   For a change in the web app, start `bash web/e2e/mock/start.sh`. Then run
   `node web/e2e/journeys.mjs http://127.0.0.1:3010`: 216 steps, about two minutes, free. Run one browser
   suite at a time. After a change of the headers in `web/next.config.ts`, also run
   `node web/e2e/policy.mjs http://127.0.0.1:3010`.

4. Open a pull request. GitHub runs the same checks.
5. When the database changes, add a new migration. Write it so that the live code works with it, and run
   `supabase db push` **before** the merge.
6. Merge only after the owner approves. The merge deploys the live app.
7. Run the live checks from `backend/`, for example
   `uv run python -m scripts.memory_check https://mitro-reads.vercel.app`. All of them are in the
   [README](README.md#test).

## Before a merge

A merge to `main` deploys the live app. Do these steps in order:

1. In the branch, run `supabase migration list` and compare it with `supabase/migrations/`. Then run
   `supabase db push`. If the new code is live first, the parts that need the new tables fail.
   When `supabase/config.toml` changed, run `supabase config push` after that, and read the difference
   that it shows before you agree.
2. Make a preview with `vercel deploy`. First check which database and keys the preview uses.
3. Test the preview on a real phone: sign-in, a question by voice, the briefing.
4. Merge, only after the owner approves. Then make sure that Vercel shows a completed deployment.
5. Run the live checks. They cost money, so ask first.

For the guests (`20261229150000_guests.sql`), the order is: `supabase db push`, then
`supabase config push` (it turns on the anonymous sign-in), then the merge. The old code refuses a guest,
so nobody can use one before the merge. To go back, turn off the anonymous sign-in, deploy the old code,
and then run `supabase/rollback/20261229150000_guests.sql`.

These steps are still open for the state that is live now:

1. For Telegram, make a bot with BotFather, put `TELEGRAM_BOT_TOKEN` in `.env` and follow
   `backend/scripts/setup_telegram.py`. A bot from before needs `start` again: it sends the menu of commands
   and asks Telegram for the presses of buttons. Then link your own chat first, and look at one day of messages.
2. Read some texts of "The story so far" in more than one language before readers see them. The prompt
   `recap_v2.md` passed the layout check for six chapters of "Alice" in English, Hindi and Kannada.
3. Ask one question by voice in each of the eight languages that are new since 2026-12-28, and listen
   to the answer. Each one had only one live question, outside the app. See
   [Limitations](docs/limitations.md#languages).

To go back to code from before the eight languages, run
`supabase/rollback/20261228090000_more_languages.sql` **before** the old code is live. The old code gives
an error for a reader who has one of them.

## Alerts

`.github/workflows/alerts.yml` looks at the live app about every 15 minutes. While something is wrong, one
issue "Alert: the live app has a problem" is open. GitHub sends an email to the person in the repository
variable `ALERT_ASSIGNEE`. The issue closes by itself when the problem is gone.

| Code | Meaning | What to do |
| --- | --- | --- |
| `site_down`, `api_down` | The site or the API gave no good answer three times | Look at Vercel and Supabase |
| `status_unreadable` | `GET /api/v1/status` failed | Look at the logs of the API in Vercel |
| `server_errors` | A request crashed in the last hour | Read `select * from server_errors`, then the Vercel log |
| `ai_no_credit` | The newest paid call found an empty Sarvam balance | Add credit |
| `ai_failing` | Half of the AI calls of the last hour failed, and at least three | Look at `error_code` in `model_calls` |
| `ai_daily_limit_near` | 90% of `DAILY_SPEND_LIMIT_INR` is used | Raise it, or wait |

It does not see errors in the browser, or errors that background work catches and only logs. GitHub can start
a schedule late, and stops it after 60 days without a commit.

## Open work

| Pull request | State |
| --- | --- |
| [#19](https://github.com/Sathvikar01/mitro/pull/19) streamed speech and evidence | Draft. It has conflicts with `main`. The owner decided: no merge and no deployment before 2026-12-30 |
| [#17](https://github.com/Sathvikar01/mitro/pull/17) language version | Draft. It failed its gate |
| [#21](https://github.com/Sathvikar01/mitro/pull/21) answer experiments | Draft. Rejected, kept as a record |

The reports of phase 6.2 (#20) are merged into the branch of #19, not into `main`.

Known limits of the new design:

- Lighthouse on a phone was 82 to 93, and the goal was 95. The computer had 100. This was before the
  change of 2026-12-28, and it was not measured again.
- The landing page shows one question with its answer and voice in ten languages (`ASKED` in
  `web/components/example.tsx`). The answers and voices came from Mitro on 2026-12-28 and before. An AI
  model wrote nine of the ten questions. A native reader must check the questions and the answers.
- The app has no legal pages, only [docs/privacy.md](docs/privacy.md). The owner must supply the text.
- A Kannada briefing still has some English labels.
- Poems in the demo EPUB show as prose, because the backend joins their lines.
- Voice was tested with mocked services only, not on real phones.
- `web/e2e/walk.mjs` and `briefing.mjs` do not know the new pages. An update needs paid calls.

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
| All database tests fail with "server closed the connection" | An old test server in `~/.cache/mitro-pg` still runs, but its program folder is gone. Its log says "CreateProcess() call failed". Stop that `postgres` process, or set `TEST_DATABASE_URL` to another server |
| Next.js behaves in an unexpected way | This version is new. Its own guide is in `web/node_modules/next/dist/docs/` |

## What to do next

First deploy the new state, see above. The other steps need a person. The code is ready for each of them.

1. **Get real sessions.** A person makes an account, reads for some minutes, asks at least one question
   by voice and closes the book. In Settings, under Privacy, the person agrees to "The Mitro team can use
   my reading history". Then run `uv run python -m scripts.real_history` in `backend/`. The last line
   must be 1 or more.
2. **Let speakers of each language review** the fixed sentences in `backend/mitro/languages/`, the
   answers and the briefings. For Kannada and Hindi there are also test questions with a doubt, see
   [Limitations](docs/limitations.md#waiting-for-a-native-speaker).
3. **Replace the old Supabase keys** `anon` and `service_role`. [Steps](docs/key-rotation.md)
4. **Telegram:** make a bot with @BotFather and run `scripts/setup_telegram.py`. The steps are at its top.
5. **Password reset and address confirmation:** connect a mail service (SMTP) in Supabase.
6. **Hackathon:** [decisions and drafts](docs/submission.md), [demo](docs/demo.md).
