# Phase 7: audit of the agent and its decisions

State of the code: `main` 2d13b6e with the payment holds of PR #25. This audit comes before the
changes. The results are in [phase-7-report.md](phase-7-report.md).

## 1. Which skills apply

| Skill | Applies | Used for |
| --- | --- | --- |
| agent-architecture | Yes | Mitro is a workflow with fixed steps and one model. It is not a free agent, and it must stay so |
| deterministic-authority | Yes | The authority matrix in part 3 |
| agent-cost-and-latency | Yes | Translation cost, repeated work, one time limit for a request |
| agent-failure-recovery | Yes | What happens when an optional step fails, and when the time is over |
| agent-observability | Yes | The trace of one answer |
| evidence-provenance | Yes | The link from an answer to the passages and the model calls behind it |
| context-engineering | Yes | What each call sees, and why |
| agent-guardrails | Yes | The final checks. They exist and stay the only way to the reader |
| agent-state-and-memory | Yes | States of a question. The memory rules do not change |
| structured-output-design | Yes | Codes for a refused reply, in place of a search in its text |
| agent-testing | Yes | Tests with a scripted model for each path |
| tool-design | In part | The model has no tools. The rule "one narrow client" already holds in `sarvam.py` |
| rag-engineering | In part | Only the query. The search itself did not change in this phase |
| agent-security | In part | Checked: the text of books and readers stays data. No new surface |
| agent-evals | In part | No prompt changed, so no paid evaluation is necessary |
| prompt-engineering | Checked | No production prompt changes. All have fewer than 100 lines |
| human-in-the-loop | Checked | The reader confirms a transcript and can correct a memory. Nothing new is necessary |
| agent-orchestration | No | One model and one writer. More agents would add cost and no decision |
| tool-evals | No | There are no tools that a model chooses |
| agent-development-workflow | Yes | The order of the work: audit, proposals, small changes, checks, review |

These are the 19 agent-engineering skills and `context-engineering`.

## 2. The path of one question

```
question
  1  save the event, find an earlier answer to the same key        code
  2  hold money, or refuse                                         code + database lock
  3  choose the route: spoiler, translate, explain, ask            code (word patterns)
  4  spoiler: fixed sentence, stop                                 code
  5  words that can be about the reader? judge them                code, then model (own_words_v1)
  6  only about the reader: show the saved words, stop             code
  7  translate and make vectors                                    Mayura, embeddings
  8  passages: the selection and its neighbours, or a search       code, with the reader's place
  9  notes and wishes that are near                                code (similarity limit)
 10  write the answer, at most one correction                      model (answer_v1 or answer_v5)
 11  check it: layout, language, quotes, names, claims             code
 12  selection was not enough: search wider, write once            code decides, model writes
 13  notes spoiled the answer: write once without them             code decides, model writes
 14  one last look at the chosen note, 3 s                         model (note_check_v1)
 15  save the answer, the citations and the notes                  code, one transaction
```

Most chat calls for one question: 6 (judge 1, answer 2, wider 1, without notes 1, note check 1).
A usual question has 1. `sarvam.py` can send each call twice when the service fails.

### Other paths

| Path | Model decides | Code decides |
| --- | --- | --- |
| Memory run (`dream_v2`) | Which memories the events support | Which events it sees, evidence, limits, what becomes active (`gate.py`) |
| Briefing (`brief_v1`) | The words of the scene | When, which passages, names, length. No scene: the briefing is shorter |
| Connections (`connect_v1`, `link_check_v1`) | Whether two passages belong together | Pairs, quotes, names, place of the reader |
| Voice, Telegram | Nothing | Everything |

## 3. Who decides

| Decision | Authority | Why |
| --- | --- | --- |
| What the reader can see (spoiler limit) | Code and SQL | A rule. The model never sees later pages |
| Direct request for a spoiler | Code | Few forms, and a wrong "no" is cheap. The checks at the end catch the rest |
| The question is about the book, the reader, or both | Rules first, model second, rules last | Needs meaning. The rules only choose who is asked, and derive the answer from the model's reading |
| Which passages | Code | Search with two rankings and a fixed size |
| Which note fits the answer | Model, two looks | Needs meaning. A similarity limit chose wrong notes in Phase 6 |
| The words of the answer | Model | Its task |
| Whether the answer can be shown | Code only | A model must not approve its own answer |
| Spending | Code and a database lock | A rule about money |
| What becomes a memory | Code, from the proposals of a model | The evidence rule |
| Retry, wider search, stop | Code | Fixed numbers |

Result: the borders are right. No decision has to move from the model to code or back.
The weak points are in the *cost*, the *time* and the *record* of the steps.

## 4. Weak points

| # | Weak point | Evidence | Result for the reader |
| --- | --- | --- | --- |
| W1 | The same question is translated up to three times, together with English words of the book | `_prepare` in `answers.py` was called at four places without a memory. Translation costs 0.002 INR for a character | A 600-character Kannada question with a selection costs up to 4.40 INR for translation. One answer costs about 0.03 INR |
| W2 | The hold was a fixed 0.20 INR | PR #25 | Requests together could pass the limit of the day. Fixed in PR #25 |
| W3 | Money is held before the route is known | `enforce_limits` came before `choose_route` | At the limit, Mitro refuses also the free fixed answer |
| W4 | The model is called with no passages | A search in a book where only a heading is read | Two paid calls that cannot pass the checks, then an error in place of a clear sentence |
| W5 | No time limit for the full request | 30 s for each HTTP call, two tries, up to six chat calls. The web page stops at 90 s | The reader sees an error, and the server continues to pay. A hold ends after 180 s |
| W6 | An optional step can destroy a good answer | A service error in the wider search raised 503, although a checked answer was ready | The reader loses an answer that was correct |
| W7 | The code for a refused reply comes from words in its message | `_reason_code` searched for "name", "layout" and others | A new sentence changes the statistics, and `_only_claims` uses this code to decide a path |
| W8 | A call that is stopped by our own time limit leaves no record | `_within` cancels it before `log.add` | The note check looks free and fast when it is slow |
| W9 | An answer has no link to its model calls, its path or the passages that the model saw | `EXPLANATION_GENERATED` holds only the citations | "Why did it say this?" cannot be answered later |
| W10 | A second request with the same key, while the first one runs, pays again | No check for a running request | Rare: the web page makes one key for one press. W5 removes the usual cause |

## 5. Proposals, in order of value

| # | Proposal | Fixes | Risk | Decision |
| --- | --- | --- | --- | --- |
| P1 | Translate the reader's words once for each request, and the words of the book only when they are not English | W1 | Low: the query for memories with a selection changes a little | Do |
| P2 | Choose the route first. Free answers hold no money | W3 | Low | Do |
| P3 | Fixed sentence when nothing is read | W4 | Low | Do |
| P4 | One time limit of 75 s for a request, inside the one client | W5 | Low: below the 90 s of the page | Do |
| P5 | An optional step that fails keeps the answer that is ready | W6 | Low | Do |
| P6 | A code on each refusal | W7 | None | Do |
| P7 | Record stopped calls | W8 | None | Do |
| P8 | A trace in the answer event: request, route, steps, passages. Numbers and ids only | W9 | Low: old events stay valid, no migration | Do |
| P9 | Lock for a running request with the same key | W10 | More state for a rare case | Not now |
| P10 | Let a model choose the route or the steps | None | More cost, less control | No |
| P11 | A second model that approves the answer | None | Cost for each answer. The checks in code are exact | No |
| P12 | A limit on the number of chat calls | None | The steps already limit it to 6. A test holds this number | No |
