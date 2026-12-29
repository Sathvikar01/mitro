# Embedding providers

State: baseline `5a2faf9`, 2026-12-29. Production code does not import the new package.
All tests use a mocked transport. **They do not prove that a live service works.** No call to a provider was made.

Paths without a folder are in `backend/mitro/`. "Silent" means: no error, only worse results.

## 1. Inventory

### Where vectors are made

| Place | Text sent | If the model changes |
|---|---|---|
| `config.py:26` `embedding_model` | Model name, one setting | Silent. A new name changes all new vectors, and the old rows stay |
| `ai/sarvam.py:28` `VECTOR_SIZE = 768` | - | Another size: each call fails as `bad_vectors`; callers store null or use words only |
| `ai/sarvam.py:220-234`, `_vectors` :294 | - | Sorts by index and checks only the count. Indexes 0,0 or 5,7 or `true` pass, NaN and zero vectors also. Silent wrong order |
| `memory/recall.py:127-135` `embed_texts` | `title: none \| text: {t or '-'}` | Prefix is for Gemma. Silent. After an error: null for each text |
| `memory/dream.py:137`, `:245`; `memory/center.py:105` | Through `embed_texts` | As above |
| `memory/own_words.py:276-280` | Same prefix, made at read time for events without a stored vector | Old query and new event vectors can mix. Silent |
| `ai/retrieval.py:114-116` | `task: search result \| query: {t}`, original and English | Silent |
| `reading/books.py:177-181` | `title: {chapter} \| text: {passage}`, 64 at a time | Silent |
| `scripts/memory_eval.py:306`, `companion_eval.py:126`, `memory_lab.py:107` | Own copies of the prefix, with `none` in place of the chapter title in the first two | Silent. Passage texts differ from production already now |

### Where vectors are stored (no row says which model made it)

| Column | Notes |
|---|---|
| `passages.embedding vector(768)`, `20261225090000_reading_foundation.sql:78` | Can be updated; seed script fills nulls (`seed_shared_books.py:61`) |
| `memories.embedding vector(768)`, `20261225180000_reader_memory.sql:48` | The trigger refuses an update (`20261228150000_restore_memories.sql:15-16`). A null is never repaired |
| `memory_checkpoints.source_embedding vector(768)`, `20261229000000_source_vectors.sql:3` | Set to null when a memory is deleted. The checkpoint stays |

Another size fails in the database. Another model of 768 dimensions is accepted: **silent**. There is no vector index; all searches are exact.

### Where a cosine decides (`<=>` is cosine distance)

| Place | Rule | Origin of the number | If the model changes |
|---|---|---|---|
| `memory/gate.py:32,274` | Same claim: >= 0.935 | 21 pairs: same >= 0.937, opposite <= 0.923. A gap of 0.014; split not recorded | Silent: duplicates stay, or different claims are refused as duplicates |
| `memory/recall.py:36,385` | A note below 0.63 is not a candidate | Kept 87 of 91 useful notes, removed 348 of 1057. The phase report names it as probable cause of lost notes for mixed writing (`docs/phase-6-1-1-report.md:88`) | Silent: all or no notes go |
| `memory/own_words.py:172,212,332` | Closeness >= 0.63 selects the anchor of a change | **Borrowed.** 0.63 was measured for English question against memory, not for source words or the original language | Silent |
| `memory/links.py:23,57` | Link hint: >= 0.72 | Not measured (its comment says so) | Silent |
| `memory/own_words.py:296-300` | Cosine + max. 0.1 for rare words + 0.2 for a selected passage | No measurement in the comments | Silent: a model with a smaller spread lets the bonuses win |
| `memory/own_words.py:313` | 0.6 x previous + 0.4 x own score | Same | Silent |
| `memory/own_words.py:138,175-185` | Greatest of source score and memory similarity; sort | Order only, but it mixes two kinds of text | Silent |
| `memory/recall.py:187,246,329,337` | Order: targets of a dream, nearest, candidates | Order only | Silent with mixed models |
| `memory/review.py:240` | Nearest pages | Order only | Silent |
| `companion/briefing.py:421,433` | Average of passages against memories | Order only | Silent. Both sides must be one space |
| `ai/retrieval.py:56` and `places` | Nearest 25 passages | Order only | Silent |

`memory/fresh.py` and `memory/pick.py` use no cosine.

### Null vectors after a failure

- `gate.py:273`: no similarity means that only equal text is a duplicate.
- `recall.py:384-390`: similarity unknown, so the note stays; one place is for notes found by words.
- `own_words.py:272-287`: embedded again at each read, and not stored.
- `briefing.py:433`, `retrieval.py:55`: last place, or left out.

### Tests that hold these assumptions

- `tests/conftest.py:322-331`: a bag-of-words vector with 768 places; it removes the Gemma prefixes by regex. `:319` sets the limit to -1.
- `tests/test_memory.py:520`, `test_memory_answers.py:618,706`, `test_memory_gate.py:279,293`: fixed size or fixed similarity.
- `tests/recall_lab.py:73-84` and `evals/recall/README.md:60`: 384 numbers filled with zeros to 768.

## 2. Contract (`providers/embedding.py`)

- `Space`: provider, model, version, dimensions, normalised, recipe. `Space.id` = readable part + hash of all parts. `version` is our label: neither provider reports one in the reply.
- `Vector` has its space. It refuses a wrong size, NaN, infinity, bool, zero, and (if the space says normalised) a length more than 0.001 from 1. It never repairs a length.
- `similarity(a, b)` raises `SpaceMismatch` for two spaces.
- `Embedder.embed(texts, role, calls, titles=None)`: all vectors in order, or an error. The caller makes batches of `max_texts`, so each finished batch can be kept.
- `titles` exists because passages use the title slot of Gemma. An adapter without that slot answers `unsupported`; it does not drop the title.
- Empty texts are refused. The caller must skip them; production sends `-` and then ignores that vector.

**Roles.** `document` and `query` are enough. Memory against memory (`gate.py`, `links.py`, `review.py`) compares two vectors that `embed_texts` made with the document prefix, and one stored vector serves both uses. A third role would need a second vector for each memory. The difference between the uses is in the threshold, so it is in the calibration `purpose`.

## 3. Calibration

- `calibrate` allows k false matches in n different pairs. k follows from n and the limit only, not from the scores, so the one-sided 95% bound (Clopper-Pearson) stays valid.
- Minimum of different pairs, with zero errors: 59 for 5%, 299 for 1%. Minimum of same pairs: 20 (a choice).
- The pairs must be independent and like real use. Ten pairs from one memory are not ten pairs. Code cannot check this.
- No record for a space and purpose: `is_match` is false. The words still work.
- `is_match` also uses a record with the origin `measured` or `chosen`. The origin only informs: 0.72 has no data behind it. Allow only `calibrated` records for a new space.
- By this rule 0.935 has no valid bound: 21 pairs are too few for a 5% limit.
- 0.63 is a filter that keeps useful notes. A false-match limit is the wrong goal for it. **Open:** a second function with a minimum share of kept notes, when labelled data exist.
- The ranking weights in `own_words.py:296-313` are also tuned to one space. A record for a threshold does not cover them; measure them again for a new space.

## 4. Re-embedding (specification, not implemented)

### Tables

Three tables, not one with `owner_kind`: a real foreign key with cascade is the proof that a vector goes with its owner.

```sql
-- Sketch. Not a migration.
create table embedding_spaces (id text primary key, dimensions int not null, parts jsonb not null,
  unique (id, dimensions));
create table memory_vectors (
  memory_id uuid not null references memories (id) on delete cascade,
  reader_id uuid not null references profiles (id) on delete cascade,  -- for row security
  space_id text not null, dimensions int not null,
  embedding extensions.vector not null check (extensions.vector_dims(embedding) = dimensions),
  primary key (memory_id, space_id),
  foreign key (space_id, dimensions) references embedding_spaces (id, dimensions));
-- source_vectors: the same with event_id references memory_checkpoints (event_id) on delete cascade.
-- passage_vectors: the same with passage_id, without reader_id; policy as for passages.
alter table memory_checkpoints add column vector_blocked boolean not null default false;
```

Row security and grants: as for the owner table. `reader_id` must be equal to that of the owner (composite key or trigger).
Books need this too: `briefing.py` compares passages with memories, and one query vector serves both searches.

### Steps

1. Add the tables. Register the old space (`sarvam_embedding.MEASURED_SPACE`) and the new one.
2. Deploy code that writes the old column **and** the old space in the side table. Reads do not change.
3. Copy the old columns to the side table with SQL. **Assumption:** all old rows are from `embeddinggemma-2`. No row proves it; check the deployment history first.
4. Write the new space too. Run the fill for it.
5. Compare: coverage, then the order and the labelled pairs. Calibrate each purpose for the new space.
6. Switch the reads for each reader or book (below). Keep both writes for the rollback period.
7. Stop the old writes. Later drop the old columns in a separate release.

### Fill

- Work list: owners without a row in the space (`not exists`), ordered by id, in batches of at most `max_texts`. The missing row is the state, so a stop loses at most one batch. No progress table.
- Read the text immediately before the call. Hold no transaction during the call.
- Store with `insert ... select ... from <owner> where id = any(...) for no key update ... on conflict do nothing`. Two runs at the same time cost money twice but store once.
- Use a separate budget and the paid log. A `rejected` text (for example too long) must be logged by id and skipped, or it blocks the batch for ever; divide the batch to find it.
- Include closed memories: `recall.nearest` compares a draft with them.

### Deletion during the fill

- Memories and passages: the owner is gone, so the insert selects no row. If the insert was first, the cascade deletes it.
- Source words: **the cascade is not enough.** After "forget", the event and its checkpoint stay, and only the vector is cleared. A simple fill would make it again. So the trigger `app.clear_source_vectors` must, in this order: (1) set `vector_blocked` on each matching checkpoint, also one whose old vector is null, (2) delete from `source_vectors`. The insert locks the checkpoint and requires `not vector_blocked`. The row lock makes each order of the two safe under READ COMMITTED. This is reasoning, not a test; it needs a test with two connections.
- Old checkpoints with a null vector: a failed call, an old row and a forgotten one look the same. The support link of a deleted memory is gone, so SQL cannot separate them. Fill only checkpoints that have an old vector; set `vector_blocked` for the others.
- `own_words.py:272-287` already embeds null rows at read time, also after "forget". It does not store the result. This is present behaviour; the owner must say if it is intended.
- A text that is already on its way to the provider cannot be called back. Its reply is discarded.

### Reads in a mixed state

- The rows select the space, not a setting: for one read, take the newest registered space in which all visible owners with a vector are covered, or else the older one. Embed the question in that space.
- Compare only rows with that `space_id`. Never merge scores of two spaces in one order.
- An owner without a row in that space is treated as "no vector" (found by words), as today.
- A `where space_id = ...` filter must come before the operator is evaluated; use a join or a materialized step. Two sizes in one operator raise an error in pgvector.
- Old instances during a deployment write only the old column. Run steps 3 and 4 again after they stop; the fill is idempotent.

### Rollback and repair

- Before step 7: switch the reads back. The old space was written all the time. After the drop, a rollback needs a full fill.
- Repair of nulls is the same fill for the current space. The side table makes it possible for memories, because the trigger protects only the `memories` row.
- A provider that changes a model without a new name: embed a few fixed public sentences each day and compare with stored vectors. On a difference, make a new `version`. (Idea, not built.)

### Index

Not now. One reader has few vectors, and an exact search after a filter on the reader or book is correct. Consider an index only when a measured exact search misses its time target. Then: one partial index for each space with a cast to a fixed size, and a recall test, because an approximate index with a filter can lose rows.

### What Phase 1 can change (read in its worktree, not final)

- `20261229120000_memory_closing.sql` replaces `app.check_memory()` and its list of mutable columns. A later migration must start from that version. Side tables need no change of it.
- It adds `closed_event_ids`. `clear_source_vectors` looks at `event_ids` and `memory_ids` only. Decide if the words that closed a memory must also lose their vector when the memory is forgotten.
- Thresholds and null handling in `gate.py` can still change. Then update `sarvam_embedding.MEASURED`; a test compares it with `gate.SAME_CLAIM` and `links.NEAR`.

## 5. Adapters

| | Sarvam | Voyage AI |
|---|---|---|
| Request | `POST /v2/embeddings`, `model`, `input` | `POST /v1/embeddings`, also `input_type`, `output_dimension`, `truncation: false` |
| Role | Prefix in the text; the service adds none [S1] | `query` or `document`; the service adds its own words [V1] |
| Size | 768 for `embeddinggemma-2`; a `dimensions` value gives 400 [S1] | 256, 512, 1024, 2048 for some models; others have one size [V1] |
| Length 1 | Yes [S1] | Yes [V2]. Not stated for a reduced size |
| Texts in a call | **No limit found.** 100 is our number | 1000; also 120K to 1M tokens, by model [V1] |
| Long text | Over 8192 tokens fails the request [S1] | Cut by default; we send `truncation: false`, so it fails [V1] |
| Usage | `prompt_tokens`, `total_tokens` [S1] | `total_tokens` only [V1] |
| Errors | Common meaning of the status | 400, 401, 403 (blocked IP), 429, 5xx [V3]. No `Retry-After` found [V4] |

- Voyage says that its 4 series models are compatible with each other [V2]. The contract still treats them as different spaces, because a threshold was not measured across them.
- For Voyage models with one fixed size, it is not known if `output_dimension` is accepted.
- Voyage replies name the model; another name is an error. For Sarvam the documentation read here does not show the reply name, so it is not checked.

Sources: [S1] <https://docs.sarvam.ai/api/token-factory/models/embeddinggemma-2> · [V1] <https://docs.voyageai.com/reference/embeddings-api> · [V2] <https://docs.voyageai.com/docs/faq> · [V3] <https://docs.voyageai.com/docs/error-codes> · [V4] <https://docs.voyageai.com/docs/rate-limits>
