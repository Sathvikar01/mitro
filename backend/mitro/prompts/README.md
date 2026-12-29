# Prompt pack

| File | Used for | Model |
| --- | --- | --- |
| `answer_v1.md` | Explain, translate, and answer about the book | `sarvam-105b-conversations`, reasoning off |
| `answer_v2.md` | The same, when memories of the reader were recalled | the same |
| `answer_v4.md` | Replaces `answer_v2.md` since phase 2.1. The model never writes about the reader. | the same |
| `dream_v1.md` | Propose memories after a session | the same |
| `dream_v2.md` | Replaces `dream_v1.md` since phase 2.1 | the same |
| `dream_v3.md` | Replaces `dream_v2.md`. A repeated thought names its memory and becomes one more source | the same |
| `answer_v5.md` | Replaces `answer_v4.md` since phase 6.1.1. It answers from the passages first, and then says for each note whether it belongs to the question | the same |
| `note_check_v1.md` | A second look at the notes that `answer_v5.md` chose | the same |
| `claim_check_v1.md` | Is each sentence of an answer, a briefing or a recap shown by the passages? | the same |
| `meaning_check_v1.md` | Compare each new memory with the whole words of the reader before it is saved | the same |
| `take_back_check_v1.md` | Does the reader take this memory back, before a run takes it away? | the same |
| `relation_check_v1.md` | What do later words do to an older memory: replace, refine, repeat, nothing? Off by default (`memory_relation_check_enabled`) | the same |
| `review_v1.md` | Suggest which memories of earlier sessions repeat, duplicate or contradict each other | the same |
| `review_v2.md` | Replaces `review_v1.md`. Also across books, and a contradiction is a change of view. It judges each close pair that the code names | the same |
| `shared_check_v1.md` | Does each note alone say what the reason of a link says that all share? | the same |
| `moment_v1.md` | Does one earlier note of the reader belong to the page that they have just reached? It gives a relation and a quote, and nothing that it writes is shown | the same |
| `brief_v1.md` | The scene and the question of a briefing | the same |
| `recap_v2.md` | The story so far: one part of the book that the reader has read | the same |
| `connect_v1.md` | Until phase 6.4: suggest one link between two books | the same |
| `link_check_v1.md` | Until phase 6.4: check that both passages show the link | the same |
| `theme_check_v1.md` | Replaces the two above since phase 6.4. It answers one question about each passage alone and writes nothing that is shown | the same |
| `word_v1.md` | The meaning of one to three words, for the small card in the book. 20 live words in 5 languages were good on 2026-12-29; no native speaker has read them | the same |

`ai/prompts.py` fills in the language, the script, the task and the form of the answer.

## Rules

- A released prompt does not change. A change is a new file, for example `answer_v2.md`, and a new
  value of `ANSWER_PROMPT`. Each EXPLANATION_GENERATED event stores the version that made it.
- The text of the book is data. It stands in marked blocks in the user message, never in the system
  prompt. The prompt tells the model not to follow instructions in it.
- The reply is tagged text: STATUS, ANSWER, CITATIONS, NAMES, NOTES, END. `ai/validation.py` reads it. See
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
`evals/companion`. `theme_check_v1.md` has not run against a live model yet. `recap_v2.md` asks for three events, because
most replies to `recap_v1.md` were too long and the check refused them. `answer_v5.md` and `note_check_v1.md` were tuned only on
the development sets of `evals/memory/phase-6-1` and `evals/memory/phase-6-1-1`. `pick_v1.md` and `fits_v1.md` of phase
6.1 were replaced before a release and are in the Git history. `review_v1.md` was tuned only on `evals/checks/review_dev.json`. See `docs/experiments.md`.
