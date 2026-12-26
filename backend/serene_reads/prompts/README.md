# Prompt pack

| File | Used for | Model |
| --- | --- | --- |
| `answer_v1.md` | Explain, translate, and answer about the book | `sarvam-105b-conversations`, reasoning off |
| `answer_v2.md` | The same, when memories of the reader were recalled | the same |
| `answer_v4.md` | Replaces `answer_v2.md` since phase 2.1. The model never writes about the reader. Since phase 6.1 it sees only wishes, and the chosen notes when the reader asks for their own words | the same |
| `dream_v1.md` | Propose memories after a session | the same |
| `dream_v2.md` | Replaces `dream_v1.md` since phase 2.1 | the same |
| `pick_v1.md` | Choose the notes that belong to a question, since phase 6.1 | the same |
| `fits_v1.md` | Check each chosen note alone: does it belong to the question? | the same |
| `brief_v1.md` | The scene and the question of a briefing | the same |
| `connect_v1.md` | Suggest one link between two books | the same |
| `link_check_v1.md` | Check that both passages show the link | the same |

`ai/prompts.py` fills in the language, the script, the task and the form of the answer.

## Rules

- A released prompt does not change. A change is a new file, for example `answer_v2.md`, and a new
  value of `ANSWER_PROMPT`. Each EXPLANATION_GENERATED event stores the version that made it.
- The text of the book is data. It stands in marked blocks in the user message, never in the system
  prompt. The prompt tells the model not to follow instructions in it.
- The reply is tagged text: STATUS, ANSWER, CITATIONS, NAMES, END. `ai/validation.py` reads it. See
  `docs/audit.md` for the test against JSON.
- The layout in the prompt is a filled example. The model copies placeholders such as `<ref>`.
- The words of the reader and stored memories are data too. They stand in marked blocks of their own.
- The prompt is not a safety barrier. `ai/validation.py`, `ai/answers.py` and `memory/gate.py` check
  every reply.
- A prompt has at most 100 lines.

`answer_v1.md` is fixed since the first deployment. `answer_v2.md` and `dream_v1.md` were tuned only on
`evals/memory/dev.json`. The 30 frozen scenarios were run after the last change. `answer_v3.md` was an
experiment that was never released. `answer_v4.md` and `dream_v2.md` were tuned only on `interference.json`
and `dev.json`. `brief_v1.md`, `connect_v1.md` and `link_check_v1.md` were tuned only on
`evals/companion`. `pick_v1.md` and `fits_v1.md` were tuned only on `evals/memory/phase-6-1/dev.json`. See `docs/experiments.md`.
