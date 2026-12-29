# Phase 2A: provider abstraction and domain independence

Baseline `5a2faf9`. Branch `feature/memory-phase-2a`, local only. Production code, schemas and migrations did not change, and production does
not import the new packages (`tests/phase2a/test_boundaries.py` proves it).

**All provider tests use mocked HTTP. No live provider was called, so live compatibility is not proven.**

| Deliverable | File |
|---|---|
| Provider dependency inventory, LLM contract | [llm-providers.md](llm-providers.md) |
| Embedding inventory, contract, calibration, re-embedding | [embedding-providers.md](embedding-providers.md) |
| Domain inventory and policy specification | [domain-policy.md](domain-policy.md) |
| Storage proposal | [storage.md](storage.md) |
| Evaluation contract, holdout protocol | [evaluation.md](evaluation.md) |
| Development scenarios | `backend/evals/phase2a/dev_reading.json`, `dev_work.json` |
| Phase 1 compatibility and integration checklist | [phase-1-checklist.md](phase-1-checklist.md) |
| Independent review | [review.md](review.md) |

## Code

| Package | Modules | May know |
|---|---|---|
| `mitro/providers` | `base`, `chat`, `embedding` | No provider, no domain |
| | `sarvam`, `sarvam_chat`, `sarvam_embedding`, `anthropic_chat`, `voyage_embedding` | One provider |
| `mitro/domains` | `contract` | No provider, no domain, only the standard library |
| | `reading`, `work` | One domain, no provider |

## Reconciled decisions

| # | Point | Decision |
|---|---|---|
| D1 | Chat and embedding adapters were built in two ways | One way: the caller makes the client with `client(base_url, key)`; the adapter gets client, model or space, prices, limits. Sarvam's client and error rules are in one module |
| D2 | One contract for chat and embeddings, or two? | Two. No embedding service of Anthropic exists, so one object for both would force a pair of providers |
| D3 | Where does a verdict of a model become a decision? | Only in `Change.fair` and `Change.closes`. Anything but a complete, clear reply is `unknown`. `unknown` never closes a memory. For a new memory it refuses too, except for the exact and whole words of the user; work allows that only for a typed setting |
| D4 | Can a similarity close a memory? | No. `Change` has no field for a score. A threshold can only find candidates |
| D5 | Capabilities | Data on the model object. An unsupported request fails before it is sent. No emulation, no fallback |
| D6 | Cost | An amount with a currency, or `None` for unknown. Never added across currencies, never 0 for unknown |
| D7 | `EvidenceSource`, `Budget`, `Visibility.sql` of the Phase 0 target | Not built. They need the final code of Phase 1, and nothing here would use them |
| D8 | Storage | A document with conformance rules. No Protocol in code, because no second store exists |

## How failures stay without effect

1. An adapter gives a complete result or a `ProviderError`. There is no partial result.
2. The caller maps an error, a cut reply, a refusal or an unclear reply to `unknown`.
3. `contract.check` closes nothing on `unknown`, and stores no sentence of a model (D3). It uses no model and no network.
4. The policy of a domain is asked last, so it can add a refusal and cannot remove one.

`test_boundaries.py` runs this chain for both chat adapters with 8 kinds of failure, and for both embedders. Step 2 is a function in the
test: the real caller is `memory/dream.py`, which Phase 1 changes now.

## Limits

- The work domain has rules and scenarios, but no prompts. No model has run in it.
- The visibility rule is a Python function. The store needs the same rule in SQL ([domain-policy.md](domain-policy.md), "Limits").
- The scenarios are written by a model that knew the contract. They test rules, not quality.
