# Prompt pack

| File | Used for | Model |
| --- | --- | --- |
| `answer_v1.md` | Explain, translate, and answer about the book | `sarvam-105b-conversations`, reasoning off |

`ai/prompts.py` fills in the language, the script, the task and the form of the answer.

## Rules

- A released prompt does not change. A change is a new file, for example `answer_v2.md`, and a new
  value of `ANSWER_PROMPT`. Each EXPLANATION_GENERATED event stores the version that made it.
- The text of the book is data. It stands in marked blocks in the user message, never in the system
  prompt. The prompt tells the model not to follow instructions in it.
- The reply is tagged text: STATUS, ANSWER, CITATIONS, NAMES, END. `ai/validation.py` reads it. See
  `docs/audit.md` for the test against JSON.
- The layout in the prompt is a filled example. The model copies placeholders such as `<ref>`.
- The prompt is not a safety barrier. `ai/validation.py` and `ai/answers.py` check every reply.

`answer_v1.md` was tuned during development and is fixed since the first deployment.
