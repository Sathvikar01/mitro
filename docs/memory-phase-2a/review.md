# Independent review

A separate agent with no part in the work reviewed `3eb79df` against the code, the official API documents and Phase 1 at `5a0f693`.

**Result: accept with changes. No blocker. Its own decision for Phase 2B: CONDITIONAL GO.** It made 34 mutations in copies: 29 made a test
fail, 5 did not. The lead applied every finding in the next commit. The reviewer has not checked that commit.

| # | Severity | Finding (how verified) | Resolution |
|---|---|---|---|
| 1 | Medium | A second copy of a quote avoids the order check in `reading.py` (executed) | Repaired: the sentence at the span is read. Production `gate.sentence_with` has the same limit: checklist I26 |
| 2 | Medium | A clear "no" was ignored for whole words, and a kind was not checked (executed) | Repaired: "no" always refuses. Work needs a "yes", except for a typed setting. D3 is corrected |
| 3 | Medium | Old words can return beside a corrected memory when no target is given (executed) | The check cannot see it. Stated in the contract and in domain-policy.md, a forbidden state in both `correction` scenarios, checklist I25 |
| 4 | Medium | A very deep JSON reply raised `RecursionError` (executed) | Repaired |
| 5 | Medium | Five gaps in the checklist (read) | Added: I20 to I24 |
| 6 | Low | Private text in reprs (executed) | Repaired |
| 7 | Low | A long `Retry-After` was cut to 3 seconds (executed) | Repaired: the call stops with `rate_limited` |
| 8 | Low | Text that cannot be encoded was recorded as a reply; NUL passed (executed) | Repaired: `unsupported` before the request, `bad_response` for a reply |
| 9 | Low | Own schema keywords reach Anthropic (executed, documents) | Stated in llm-providers.md. The API refuses them |
| 10 | Low | Gaps in the secret patterns of work (executed) | The five reported forms are added. A password without a label still passes |
| 11 | Low | A "chosen" threshold decides like a calibrated one (executed) | Stated in embedding-providers.md |
| 12 | Trivial | Wrong module name, missing file | Repaired |

**Deleted on its advice:** `Capabilities.context_tokens`, `DomainPolicy.prompts`, the closed list of calibration purposes, and a second copy of the
Phase 1 comparison.

**Confirmed by the reviewer:** no provider or book name in the four neutral modules; a third chat or embedding provider fits the contracts; the
calibration bound (exact values and simulation); the holdout sizes; more than 40 code references; 8 or more scenarios for each domain; the main
facts about the three APIs.

**Not checked by the reviewer:** live providers, the full backend suite, the deletion plan and row security on a real database, Voyage's statement on
length 1 and its single error codes.
