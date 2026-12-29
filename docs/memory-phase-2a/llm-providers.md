# LLM providers (Phase 2A)

Code: `backend/mitro/providers/` (`base.py`, `chat.py`, `sarvam_chat.py`, `anthropic_chat.py`). Production does not import it.

**All tests use mocked HTTP. They prove that the code follows the documents, not that a live provider accepts it.** No live call was made.

## 1. Inventory at baseline 5a2faf9

Paths are in `backend/mitro/` if no other folder is given. "Core" = the memory engine needs it.

| Dependency | Location | Assumption | Core | Seam |
|---|---|---|---|---|
| Chat request | `ai/sarvam.py:117-152` | OpenAI-like body, `temperature` 0.2, `reasoning_effort` "none" | yes | `ChatModel` |
| Chat reply | `ai/sarvam.py:147-152` | Reads only `content`. **`finish_reason` is ignored, so a cut reply looks whole.** An empty reply is `""`, not an error | yes | `Reply.finish` |
| Chat calls of memory | `memory/dream.py:300,311`, `memory/intent.py:167`, `memory/pick.py:47`, `memory/review.py:300` | Client type is `SarvamClient`; the reply is a `str` | yes | `ChatModel` |
| Line verdicts | `ai/verdicts.py:30`, used by `memory/meaning.py:37,62` and `ai/claims.py:49` | Asks again after an incomplete list; edits `log.rows[-1]`; raises `SarvamError("chat", "no_verdict")` | yes | `ChatModel`; the parser stays with the caller |
| Chat calls of the app | `ai/answers.py:584`, `companion/briefing.py:471`, `companion/connections.py:148`, `companion/recap.py:311` | The same | no | `ChatModel`, later |
| Text layout, not JSON | `ai/validation.py:3`, `docs/audit.md:64-65` | Enforced JSON breaks Kannada on Sarvam-105B | yes | Capability |
| Output limits | `memory/dream.py:42`, `meaning.py:20`, `intent.py:22`, `pick.py:18`, `review.py:49`, `ai/answers.py:61`, `ai/claims.py:18` | 200 to 1200 tokens, chosen for a model without reasoning | yes | `max_tokens` of the caller |
| Embeddings (details: agent B) | `ai/sarvam.py:220`, `memory/recall.py:132`, `memory/own_words.py:280`, `ai/retrieval.py:114`, `reading/books.py:177` | 768 numbers, Gemma prefixes | yes | Embedder |
| Speech to text | `ai/sarvam.py:154`, `ai/speech.py:59` | Multipart upload, `saaras:v4`, price for each second | no | Outside, see below |
| Text to speech | `ai/sarvam.py:176`, `ai/speech.py:117`, `companion/briefing.py:607` | `bulbul:v4-flash`, price for each character | no | Outside |
| Translation | `ai/sarvam.py:200`, `ai/retrieval.py:127` | Fixed `mayura:v1`; a timeout is not retried | no | Outside |
| Language codes, voices | `languages/__init__.py:29-32`, `ai/sarvam.py:23-24`, `ai/speech.py:29` | Sarvam codes (`od-IN`) and speakers are in the language data | no | Speech adapter |
| Prices in INR | `ai/sarvam.py:31-38`; also imported by `ai/speech.py`, `ai/answers.py:551`, `ai/compare.py:55`, `reading/books.py:10` | One currency, constants in code | cost only | `ChatPrices`, configuration |
| Payment holds | `ai/sarvam.py:40-50`, `ai/limits.py`, `memory/dream.py:218`, `memory/review.py:200`, `memory/center.py:104` | INR, sized for Sarvam prices; one balance for all readers | yes | Budget (not built here) |
| Settings, env | `config.py:18-26` (`SARVAM_API_KEY`, base URL, four model names), `.env.example:2`, limits in `config.py` ("INR") | One provider for all services | yes | Composition code |
| Flags through the client | `sarvam.settings` in `memory/dream.py:94,132,248`, `memory/review.py:122`, `ai/answers.py:277,311`, `ai/compare.py:51,78`, `ai/limits.py:18`, `ai/speech.py:72` | The model client carries the settings of the app | yes | Pass settings on their own |
| Call ledger | `ai/sarvam.py:63-95`; table `model_calls` in `supabase/migrations/20261225090000_reading_foundation.sql:174` | See section 5 | yes | `Calls`, `Attempt` + one mapping |
| Readers of the ledger | `ai/limits.py:34`, `reading/history.py:219-227`, `scripts/memory_check.py:323`, `memory_eval.py:102`, `memory_lab.py:195`, `companion_eval.py:206`, `live_check.py:340` | `cost_inr` is a number that can be added | no | The same mapping |
| Errors | `SarvamError` in `memory/dream.py:152`, `review.py:143`, `own_words.py:281`, `recall.py:133`, and all app callers | `service` + `code`; codes such as `chat_unavailable` are stored on runs | yes | `ProviderError` |
| Client lifecycle | `main.py:31,39`, `api.py` (`state.sarvam`) | One client for all services | no | Composition code |
| Scripts | `checks_eval`, `companion_eval`, `live_check`, `memory_eval`, `memory_lab`, `retrieval_eval`, `review_eval` (changes `service.MAX_ATTEMPTS`, line 99), `run_telegram`, `seed_shared_books` | Build `SarvamClient`; `sarvam_off` copies the client only to change a flag | no | Composition code |
| Tests | `tests/conftest.py:164-260` (`FakeSarvam`), `evolution_lab.py`, `recall_lab.py`, `walk_server.py`, `test_answers.py`, `test_languages.py`, `test_scripts.py` | Sarvam paths and shapes. **The fake sends no `finish_reason`** | no | Stay |

**Speech and translation stay outside the neutral contract.** The memory core never calls them, their units differ (seconds, characters),
and no second implementation is planned.

## 2. Contract (`chat.py`)

- `ChatModel.chat(messages, calls, *, max_tokens, prompt_id=None, output=None) -> Reply`.
- System messages come first. The last message is of the user: some Anthropic models refuse a prefilled answer.
- `Reply`: `text`, `finish`, `data`, `model` (as reported), `usage`, `cost`.

| `finish` | Sarvam | Anthropic | The caller |
|---|---|---|---|
| `complete` | `stop` | `end_turn`, `stop_sequence` | Uses it |
| `cut` | `length` | `max_tokens`, `model_context_window_exceeded` | Must not treat the content as whole |
| `refused` | `content_filter`, or `message.refusal` | `refusal` | Uses no text |
| `other` | none, `tool_calls`, a new word | none, `pause_turn`, a new word | Does not read it as complete |

- An empty text is an error `bad_response`, except for `cut` and `refused`. Then the reason is more useful.
- `output` is a pydantic type. Neutral code validates. `data` is set only for a `complete` reply, also when cut JSON is valid.
- Errors have only fixed words. The pydantic error quotes the reply, so it is never chained.
- A failed reply keeps its usage and cost on the `Attempt`.
- Usage: `None` = not reported. Cost: `None` = unknown. If only the cache count is missing, Sarvam input has the full price.
- No fallback, router, registry, streaming or tools. A fallback would send private text to a new party.

## 3. Capabilities

Capabilities and prices are configuration of each model object. A wrong value there is not found by a test.

| | Sarvam adapter | Anthropic adapter |
|---|---|---|
| Structured output | **Never.** The constructor refuses it | If the configuration says yes: `output_config.format` |
| Context | 32K for `sarvam-105b-conversations`, 128K for `sarvam-105b` (documents) | By model |
| Output limit | By plan: 4096, 16384 or 128000 (documents) | By model |
| Reasoning | Turned off in each request | Provider default. It uses `max_tokens`, so `cut` is more likely |
| Temperature | 0.2, as production | Not sent: API version 2026-10-21 answers 400 |
| Input tokens | `prompt_tokens` includes the cache | Sum of `input_tokens`, cache read and cache write |

**Why Sarvam has no structured output.** Its API documents `json_schema`. But in our own test (`docs/audit.md:64-65`) only 13 of 18 replies
were valid with a strict schema, and 18 of 18 with a tagged text layout. The adapter gives `unsupported` before any request. It does not put a
schema in the prompt silently: the caller must choose a text layout and parse it.

**Schemas for Anthropic.** The adapter replaces references by their content and closes each object. It removes limits on numbers and list
sizes, because the API answers 400 to them; local validation still checks them. Own keywords from `json_schema_extra` are sent as they are, and the API refuses unknown ones (`rejected`). Recursive types, free dictionaries and `oneOf` give
`unsupported`.

## 4. Errors

| Code | When | Tried again |
|---|---|---|
| `rate_limited` | 429 | yes, but not when `Retry-After` is above `max_delay` |
| `unavailable` | 408, 5xx, also 529 | yes |
| `timeout`, `network` | One try passed its limit, or no connection | yes |
| `auth` | 401, 403 | no |
| `rejected` | Other 4xx, `insufficient_quota_error` (Sarvam), `enforced_spend_limit_reached` (Anthropic, with 429) | no |
| `unsupported`, `out_of_time` | Before a request. Also text that has no UTF-8 form | no |
| `bad_response` | HTTP 200 without the promised shape, a NUL or half a character pair in the text, `schema_enforcement_failed` | no |

## 5. Differences from production

- `model_calls` cannot hold all of this. `status` has no `cancelled` (production writes `error` / `stopped`). `cost_inr` is `not null
  default 0`, so an unknown cost becomes free. There is no provider, currency or finish reason.
- Production keeps the error name of Sarvam (`invalid_api_key_error`). The new code keeps only the neutral code.
- Production retries a 429 for an empty balance and returns `""` for an empty reply. The adapter does neither.

## 6. Not verified live

1. Sarvam really sends `length` for a cut reply, and `content_filter` or `refusal` for a refusal.
2. Sarvam includes cached tokens in `prompt_tokens`. Its documents do not say it; production assumes it.
3. The HTTP status of `insufficient_quota_error`.
4. Anthropic accepts each converted schema, and always reports all three input counts. Without one of them, the input is `None`.
5. Haiku 5.5 has a higher price above 100,000 input tokens. `ChatPrices` has one price, so the cost would be too low there.
6. `x-should-retry` of Anthropic is not read. The number of tries is small.

## 7. Sources (read on 2026-12-29)

Anthropic: [errors](https://platform.claude.com/docs/en/api/errors),
[stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons),
[structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs),
[schema rules](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/schema-rules),
[cache usage](https://platform.claude.com/docs/en/build-with-claude/prompt-caching),
[pricing](https://platform.claude.com/docs/en/about-claude/pricing). The rule on `temperature` comes from the bundled `claude-api` skill, which
cites the [version guide](https://platform.claude.com/docs/en/api/migration-2026-10-21).
Sarvam: [chat reference](https://docs.sarvam.ai/api-reference/chat/chat-completions),
[chat guide](https://docs.sarvam.ai/api/token-factory/chat-completions).
