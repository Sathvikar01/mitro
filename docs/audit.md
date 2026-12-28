# Audit before implementation

Checked on 2026-12-25.

## 1. Serene (github.com/anantamlab/Serene)

Read at commit `3c5e944` (651 files). The repository was only read. Nothing in it was changed.

**Architecture.** A Python application built on one rule: a language model proposes, deterministic
code decides. Main dependencies: pydantic, with psycopg, neatlogs and inspect-ai as options, and
pgserver for tests. The database has 10 Supabase migrations.

**Evidence ledger.** `serene/ledger/service.py` with SQL triggers. Events are append-only and linked
by hashes. The event vocabulary is closed. Row level security separates the owners.

**Memory system and Dream pipeline.** `serene/memory/dream.py` runs ORIENT, CONSOLIDATE, REFLECT,
CHALLENGE, VERIFY and PROPOSE_PATCH with read-only access. After that a deterministic critic, an
evidence verifier with six checks and a promotion gate decide. One component alone writes accepted
memories to Git.

**Licence.** The repository has no licence file. Public code without a licence is not free to copy.

### Decision: use the ideas, copy no code

| Part of Serene | Decision | In Mitro |
| --- | --- | --- |
| Append-only event ledger | Adapt the idea, rebuild | `reader_events` with an update trigger that refuses changes. The owner can delete |
| Closed event vocabulary | Adapt the idea, rebuild | 12 types, one Pydantic model each. A test compares the code with the database |
| Author of each claim | Adapt the idea, rebuild | `author` is reader, model or system, fixed for each type by a database check |
| Idempotent writes | Adapt the idea, rebuild | One `idempotency_key` for each reader |
| Deterministic checks of model output | Adapt the idea, rebuild | `ai/validation.py`: layout, language, quotes, names |
| Row level security | Adapt the idea, rebuild | Every table, through a database role that owns nothing |
| Hash chain between events | Do not use | Readers must be able to delete one event. A chain would break |
| Dream, critic, promotion gate, Git memory | Not in Phase 1 | Built later in another form, see [Memory](architecture.md#memory) |
| Telegram, daily briefings | Not in Phase 1 | |

## 2. Sarvam services

Facts from the official pages, then checked with real calls.

| Service | Model in use | Limits and price |
| --- | --- | --- |
| Chat | `sarvam-105b-conversations` | 32K context. ₹10 input, ₹0.25 cached input, ₹25 output for 1M tokens |
| Speech to text | Saaras `saaras:v4` | 30 seconds for each REST request. ₹0.49 a minute |
| Text to speech | Bulbul `bulbul:v4-flash` | 2,500 characters for each request. ₹2.00 for 1,000 characters |
| Translation | `mayura:v1` | ₹2.00 for 1,000 characters |
| Embeddings | EmbeddingGemma 2, 768 values | ₹2.00 for 1M tokens |

Sources: [pricing](https://docs.sarvam.ai/api/pricing),
[rate limits](https://docs.sarvam.ai/api/getting-started/rate-limits),
[Sarvam-105B](https://docs.sarvam.ai/api/getting-started/models/sarvam-105b),
[Saaras](https://docs.sarvam.ai/api/getting-started/models/saaras),
[Bulbul](https://docs.sarvam.ai/api/getting-started/models/bulbul),
[chat API](https://docs.sarvam.ai/api/token-factory/chat-completions).

**The price of chat is not certain.** The pricing page calls the values above introductory. The
[changelog of 18 August 2026](https://docs.sarvam.ai/changelog/2026/8/18) shows ₹29.28, ₹10.98 and
₹73.20. With those prices the chat part costs about three times more. It is the smallest part of a
voice question.

**What the calls showed, and the documentation does not say:**

- `reasoning_effort: null` does not turn reasoning off. `"none"` does.
- JSON output breaks Kannada. With a strict JSON schema 13 of 18 replies were valid, with a JSON
  object 14 and 11 of 18. A tagged text layout on `sarvam-105b-conversations` gave 18 of 18.
  So the model writes plain tagged text and Python makes the structure.
- The model copies placeholders. A layout with `<ref>` came back with `<ref>` in it. The prompt
  now shows a filled example.

**Retrieval test.** 14 questions (10 of them Kannada or Hindi) on chapters 1 to 6 of Alice. Correct
passage in the first five results: raw word search 3, word search after translation 7, embeddings
9, both together 10. Raw word search found 0 of the 10 Kannada and Hindi questions. This test used
a Python BM25 and not the SQL of the product. It is why the product uses translation, PostgreSQL
full-text search and embeddings together.

## 3. Demo books

| Book | Rights |
| --- | --- |
| *Alice's Adventures in Wonderland*, Lewis Carroll (1832 to 1898), published 1865 | Public domain in India and the United States |
| *The Home and the World*, Rabindranath Tagore (1861 to 1941), translated by Surendranath Tagore (1872 to 1940), Macmillan 1919 | Public domain in India (author and translator died more than 60 years ago) and the United States (published before 1931) |

The texts come from Project Gutenberg. Its
[licence page](https://www.gutenberg.org/policy/license.html) allows free use of a public domain
text when the Project Gutenberg name and licence are removed. `scripts/build_demo_books.py` removes
them and stops if a reference stays in the file. This is a reading of the rules and not legal
advice.

## 4. Hackathon rules: open

The request did not name the hackathon and no rules were found for it. A search found only a
[news page about a Sarvam hackathon in Bengaluru](https://digitalterminal.in/tech-companies/zo-house-bengaluru-hosts-sarvam-ai-hackathon),
without rules on earlier code. Because no code was copied from Serene, a rule against reuse of code
is not a problem. A rule on when the work must start can still be one. **Someone from the team must
check the rules.**
