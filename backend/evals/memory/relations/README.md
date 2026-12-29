# Relation set: does the later statement replace the older note?

**Written by an AI (Claude), in one sitting, by hand and without templates. Open: not sealed, not
blind.** Everybody who changes the relation prompt or the topic test can read it. So a good result
here shows that the rule works on known cases. It does not show how it works for a new reader.
No person has checked the labels or the languages yet.

It was committed before any code or prompt used it. When a case is wrong, change it in a commit of
its own and say why. Do not move a case to make a result better.

| File | Domain | Pairs |
|---|---|---|
| `reading.jsonl` | Reading companion, about invented books | 183 |
| `work.jsonl` | Work assistant, about an invented company | 183 |

| Verdict | Pairs | Expected effect (contract R7) |
|---|---|---|
| `REPLACES` | 152 | `replace`: close the note, and the new view takes its place. `close`: the words only take it back |
| `REFINES` | 32 | `new_version` |
| `REPEATS` | 31 | `add_source`: one more source, no new version |
| `UNRELATED` | 151 | `keep_both`: a memory of its own. `refuse_retraction`: nothing closes |

Languages of the later words: English 215, Hindi 49, Kannada 38, Tamil 31, code-mixed 33.

## Fields

`id`, `domain`, `language` (of the later words), `case`, `note` (the older note), `kind` of the note
(`semantic`, `episodic`, `preference`), `by_reader` (the note has the reader's own words), `words`
(what the reader said later), `verdict`, `effect`.

`case` says why a pair is here: `change`, `return_to_older_view`, `wish_change`, `retraction`,
`wish_retraction`, `refinement`, `repeat`, `other_topic`, and three traps: `near_topic` (the same
person or project, another claim), `near_wish` (words like those of a wish, or a wish about something
else) and `retraction_of_something_else`.

A `near_topic` pair often shares its main word with the note. A test that only counts equal words
cannot tell it from a change. Many true changes in Hindi, Kannada and Tamil share no word with their
English note. There a word test finds no topic, and by R5 it keeps both.

## Use

    python -m scripts.memory_ops relations                              # checks the file, no model
    python -m scripts.memory_ops relations --out OUT.json --live --max-inr 5

Report `false_closings` (`UNRELATED` answered as `REPLACES` or `REFINES`) and `lost_changes`
(`REPLACES` answered as something that closes nothing) apart, each with its base. With 0 of 151 the
upper 95% limit is 2%.
