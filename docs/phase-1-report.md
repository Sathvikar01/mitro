# Phase 1 report

State on 2026-12-25. Live at https://serene-reads.vercel.app.

**Result:** 11 of 12 acceptance criteria are met. The last one, a genuine reading session, needs a
real reader. See [Plan](plan.md#acceptance-criteria).

## What works

- Library with two shared books and import of EPUB, PDF and text files
- Reader with chapters, search, text size, light and dark colours, and the exact place kept
- Highlights and notes beside the text
- Questions by voice or typing in Kannada, Hindi and English, with a transcript that the reader can
  correct
- Explain and translate for selected words
- Answers with quotes that open the passage, and Bulbul speech
- Answers that stop at the reader's place
- History of all events, with delete, reflections and consent
- Cost and latency of every model call

Decisions: see [Architecture](architecture.md#decisions).

## Automated tests

These tests use **mocked** Sarvam services. The database is a real PostgreSQL.

| Suite | Result |
| --- | --- |
| Backend, pytest | 132 passed |
| Web, vitest | 21 passed |
| Ruff, ESLint, Prettier, TypeScript, `next build` | Clean |

## Live results

These checks use the deployed app, the hosted database and **real** Sarvam calls. Accounts are
synthetic and deleted after each run. The voice is made by Bulbul, not by a person.

| Check | Result | Raw data |
| --- | --- | --- |
| Voice loop, translation, search, spoilers, history. Four runs in a row, the last on the final version | 16 of 16 in each | [1](reports/live-deployed-1.json), [2](reports/live-deployed-2.json), [3](reports/live-deployed-3.json), [4](reports/live-deployed-4.json) |
| Access by another reader | 18 of 18 refused or correct | [data](reports/isolation-deployed.json) |
| Browser walk, desktop and phone size | 21 of 21 | [screenshots](screenshots) |
| Questions about later parts of the book | 24 of 24 refused, no spoiler in the text | in the four runs |

The first live run, during development, passed only 8 of 14 checks. The causes were the reply format
of the model and the translation instruction. Both have tests now.

### Latency

Four deployed runs, measured in the client, from request to complete reply.

| Step | Calls | Median | Slowest |
| --- | --- | --- | --- |
| Speech to text | 12 | 0.35 s | 0.50 s |
| Answer about selected words | 12 | 0.41 s | 0.52 s |
| Translate selected words | 8 | 0.32 s | 0.63 s |
| Answer with search in the book | 12 | 1.54 s | 1.88 s |
| Text to speech | 12 | 1.79 s | 2.94 s |

The medians of a voice question add up to about 2.5 s from the end of the recording to the first
sound. These are few calls from one place, so they are an indication and not a benchmark.

### Cost

List prices, computed by the app, for the same four runs. The total is ₹6.48.

| Service | Calls | Cost | Part |
| --- | --- | --- | --- |
| Text to speech | 12 | ₹4.798 | 74% |
| Translation of questions | 20 | ₹1.248 | 19% |
| Speech to text | 12 | ₹0.294 | 5% |
| Chat | 56 | ₹0.136 | 2% |
| Embeddings | 36 | ₹0.002 | under 1% |

| Action | About |
| --- | --- |
| Voice question about selected words, with speech | ₹0.43 |
| Typed question that searches the book, no speech | ₹0.07 |
| Import of a book: Alice, 811 passages | ₹0.09 |

## Screenshots

| | |
| --- | --- |
| ![Kannada answer](screenshots/reader-kannada-answer.png) | ![Selection](screenshots/reader-selection.png) |
| ![Library](screenshots/library-continue.png) | ![History](screenshots/history.png) |
| ![Phone](screenshots/reader-phone-answer.png) | ![Landing page](screenshots/landing-phone.png) |

## Defects found in the live checks and corrected

| Defect | Correction |
| --- | --- |
| A signed-in reader could write a false event through the REST API of Supabase | That API is off. The isolation check tests it |
| The place was lost when the reader left during a slow save | The device keeps the place until the server confirms it. The server accepts a late save |
| The app did not open a book after import | Corrected, in the browser walk |
| No delete button for an imported book in "Continue reading" | Added, in the browser walk |

## Remaining defects

- Some Kannada and Hindi answers have wrong or odd words. A speaker of each language must review
  them. This is the most important open point for quality.
- All other limits are in [Limitations](limitations.md).

## Blocked by something outside the project

| Blocker | Who can remove it |
| --- | --- |
| A genuine reading session by a person who agrees | The team. [Steps](plan.md#how-to-meet-the-last-criterion) |
| The rules of the hackathon are not known | The team |
| Serene has no licence | Its owner. Phase 1 does not need it, because no code was copied |

## Phase 2

The technical base is ready, the data is not. See [Phase 2 readiness](phase-2-readiness.md). Phase 2
has not been started.
