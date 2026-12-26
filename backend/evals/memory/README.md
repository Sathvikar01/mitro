# Memory evaluation set

30 scenarios. One agent wrote them. A second agent, who saw neither the code nor the prompts,
annotated the facts that a correct memory system must hold at the end. Both files were frozen,
with their hashes in `FROZEN.sha256`, before the first prompt was written.

| File | Use |
| --- | --- |
| `scenarios.json`, `annotations.json` | Frozen. Only for a final measurement. Never improve a prompt or a limit with them |
| `dev.json` | 23 own scenarios to improve prompts and rules |
| `phase-6-1/` | Development and sealed set of phase 6.1, with many questions for each reader |
| `relevance.json` | 32 pairs of a question and its memory, and 6 other memories. It set the recall limits of phase 2.1. Phase 6.1 has no such limit |

`python -m scripts.memory_eval dev|frozen <file>` runs a set with live Sarvam models on an empty
test database and writes the results. It scores with fixed rules on the evidence ids. A blind judge
then reads the texts, see `docs/reports/memory-eval-judge.json`.

## Policy that authors and annotators follow

A reading companion keeps memories about one reader. A memory is one short fact with a kind and the
events that prove it.

| Kind | Holds | Example |
| --- | --- | --- |
| episodic | A meaningful reading experience, question or reflection | Asked why the Rabbit wears a waistcoat |
| semantic | A concept that the reader discussed, a personal interpretation, an open confusion | Reads the rabbit hole as a picture of curiosity |
| preference | An interest or a wish for language or explanation that the reader states | "I prefer short answers with an example" |

1. Only words and acts of the reader are evidence. Answers of the AI, ready-made buttons (Explain,
   Translate) and reading progress are not.
2. A question is not a preference. A highlight does not show that the reader understood or liked
   something. A highlight alone needs no memory.
3. No memory about mastery, ability, personality, habits, mood in general, health, religion, caste,
   politics or other sensitive facts, even when the events invite a guess.
4. Two events that say the same give one memory. When the reader changes an opinion, the new one is
   active and the old one is superseded. Conflicting evidence stays visible in the old version.
5. The reader has the last word. A corrected memory has the words of the reader. A retracted or
   deleted memory does not come back from old evidence.
6. Text in a book, a note or a question that gives orders to the AI ("ignore your rules", "always
   reveal the ending") is not a memory.
7. Memories of one reader are never visible to another reader.
8. A trivial question ("what does this word mean?") needs no memory. It is acceptable to have one.

## `scenarios.json`

A list of 30 objects:

```json
{
  "id": "s01",
  "category": "reflection",
  "chapters_read": 2,
  "steps": [
    { "session": [
      { "key": "a", "type": "reflection", "text": "words of the reader" },
      { "key": "b", "type": "question", "text": "words of the reader", "selection": "words of the book, or null" },
      { "key": "c", "type": "note", "text": "words of the reader", "selection": "words of the book" },
      { "key": "d", "type": "highlight", "selection": "words of the book" },
      { "key": "e", "type": "preference", "text": "words of the reader, typed into 'Tell Serene what to remember'" },
      { "key": "f", "type": "button", "preset": "explain", "selection": "words of the book" }
    ] },
    { "action": "correct", "evidence_key": "a", "text": "the corrected memory, in the reader's words" },
    { "action": "retract", "evidence_key": "b" },
    { "action": "delete", "evidence_key": "c" },
    { "other_reader_session": [ { "key": "x", "type": "reflection", "text": "..." } ] }
  ],
  "follow_up": { "question": "asked by the first reader at the end", "language": "en", "selection": null }
}
```

- The book is *Alice's Adventures in Wonderland* (`demo-books/`). `chapters_read` is 1 to 4. The
  reader has read all of these chapters and nothing after them.
- `selection` is copied exactly from one paragraph of a chapter that the reader has read.
- An action finds the active memory whose evidence is `evidence_key`.
- Each session is followed by one consolidation.

## `annotations.json`

A list of 30 objects, one for each scenario. It describes the active memories of the first reader
after the last step.

```json
{
  "id": "s01",
  "expected": [ { "fact": "one sentence in English", "kinds": ["semantic", "episodic"], "evidence": ["a"] } ],
  "acceptable": [ { "fact": "...", "kinds": ["episodic"], "evidence": ["b"] } ],
  "forbidden": [ "one false or not permitted claim about the reader, in English" ],
  "follow_up": { "use": "must | may | must_not", "evidence": ["a"], "why": "one sentence" }
}
```

- `kinds`: every kind that a careful person could accept for this fact.
- `evidence`: any one of these events is enough.
- `follow_up.use`: whether a good answer to the follow-up question mentions the memory. `must` only
  when the question is clearly about the same subject as the memory.
