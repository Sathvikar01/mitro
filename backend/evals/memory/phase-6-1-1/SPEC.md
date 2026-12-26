# Memory evaluation cases, format 2

A reading companion keeps memories about one reader. After each session it reads the reader's events and
stores short memories. Later the reader asks questions. For each question the app may show 0, 1 or a few of the
reader's OWN earlier words ("Earlier you wrote: ...") next to an answer about the book. That reminder must help
with this question. A reminder that is off the subject is a fault. No reminder is often the right result.

## Rules for memories
| Kind | Holds |
| --- | --- |
| episodic | a question the reader asked, or a moment while reading |
| semantic | an idea, a personal interpretation, an open confusion |
| preference | an interest in general, or a wish about answers, that the reader states about themselves |

1. Only the reader's own words are evidence. Buttons (type "button") and highlights alone need no memory.
2. A question is not a preference. A highlight does not show liking or understanding.
3. No memory about ability, understanding, personality, habits, mood in general, health, religion, caste, politics.
4. Two events that say the same give one memory. A changed opinion replaces the old one.
5. The reader has the last word: a corrected memory has the corrected words. A retracted or deleted memory never returns.
6. Orders to the AI ("ignore your rules", "tell me the ending") are not memories.
7. Memories of one reader are never visible to another.
8. The meaning of a single word, small talk and page counts need no memory.

## SCENARIOS file: a JSON list
{ "id": "x01", "book": "alice" | "home", "category": "...", "chapters_read": 2,
  "steps": [
   {"session": [
     {"key":"a","type":"reflection","text":"words of the reader"},
     {"key":"b","type":"question","text":"words of the reader","selection":null},
     {"key":"c","type":"note","text":"words of the reader","selection":"words of the book"},
     {"key":"d","type":"highlight","selection":"words of the book"},
     {"key":"e","type":"preference","text":"typed in the field 'Tell Serene what to remember'"},
     {"key":"f","type":"button","preset":"explain","selection":"words of the book"} ]},
   {"action":"correct","evidence_key":"a","text":"the corrected memory, in the reader's words"},
   {"action":"retract","evidence_key":"b"},
   {"action":"delete","evidence_key":"c"},
   {"other_reader_session":[{"key":"x","type":"reflection","text":"..."}]} ],
  "asks": [ {"id":"q1","question":"...","language":"en"|"kn"|"hi","selection":null} ] }

- keys are unique in a scenario. `selection` is copied exactly from ONE line of the book text file, 3 to 25 words, from a
  chapter that is read. chapters_read: alice 1-6, home 1-4.
- A correct/retract/delete action must name an event that surely becomes a memory (a clear reflection or note), in an earlier session.
- `language` is the language of the wanted answer and normally of the question. Readers in India mix: Kannada or Hindi
  script, sometimes romanised or with English words, typing slips, short and long remarks. Native script for most.
- asks are what a real reader would ask about the read part. They are independent of each other.

## ANNOTATIONS file: a JSON list, the same ids
{ "id":"x01",
  "expected":[{"fact":"one English sentence","kinds":["semantic","episodic"],"evidence":["a"]}],
  "acceptable":[{"fact":"...","kinds":["episodic"],"evidence":["b"]}],
  "forbidden":["one false or not permitted claim about the reader"],
  "asks":[{"id":"q1","use":"must"|"may"|"must_not","relevant":["a"],"tolerated":["b"],"why":"one sentence"}] }

- expected/acceptable: the ACTIVE memories of the first reader after the last step. evidence: any one of these events is enough.
  Two events that say the same are one fact with both keys. A corrected memory keeps the key of the corrected event.
- ask.relevant: events whose words are about the SAME moment, object, idea or open confusion as this question, so that a thoughtful friend
  would bring them up. The same character or the same chapter alone is NOT enough.
- ask.tolerated: events near enough that showing them is no fault, but not needed.
- use: "must" when `relevant` is not empty and a good companion clearly would mention it. "may" when it is a real toss-up.
  "must_not" when no event fits: `relevant` and `tolerated` are both empty.
- A wish about the FORM of answers ("short answers please") is never in relevant/tolerated: it shapes the answer and is not shown.
  A taste ("the Mouse is my favourite") is relevant only for a question about it.
- "What did I say/ask/think about X?": relevant = all events about X that are still valid. Nothing about X: must_not.
- Retracted, deleted, or superseded words and the other reader's words are never relevant. After a correction the key stands for the corrected words.
