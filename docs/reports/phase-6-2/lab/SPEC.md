# Multilingual question cases

A reading companion answers questions about an English book. The reader asks in English, Kannada or Hindi, or mixes them.
The app may use only the pages that the reader has read. Each case is one question in 7 parallel forms, so that languages can
be compared fairly.

Texts: `C:/Users/arsat/.serene-lab/kit/alice-1.txt` to `alice-6.txt` (chapters 1-6 of Alice) and `home-1.txt` to `home-4.txt`
(chapters 1-4 of The Home and the World). Read the chapters you use. Do not use outside knowledge for the reference.

## One case

{"id": "x01", "book": "alice" | "home", "kind": "...",
 "place": "6 to 14 words copied exactly: the last sentence the reader has read",
 "evidence": ["5 to 20 words copied exactly from the read part that contain the answer", "..."],
 "reference": "The facts that a correct answer must have, in English, 1-3 sentences",
 "wrong": "Typical wrong answers, in English, or \"\"",
 "events": [],
 "forms": {"en": "", "kn": "", "hi": "", "kn-en": "", "hi-en": "", "kn-latn": "", "hi-latn": ""}}

`place` and `evidence` must each stand inside ONE paragraph of the text, with its exact characters (curly quotes too).
Evidence stands before or at `place`. For `absent`, `spoiler` and `own`, evidence is [].

## Forms: the same question in each, as a real reader would say it, not a literal translation

- en: natural English
- kn, hi: natural spoken Kannada / Hindi in its own script (not formal book language; everyday loan words are fine)
- kn-en, hi-en: code-mixed. Kannada or Hindi grammar in its own script, with several English words written in Latin letters
- kn-latn, hi-latn: Kannada / Hindi written in Latin letters as people type on a phone, with irregular spelling, few English words

Vary length, politeness and word order between cases. No form may give away the answer or add facts.

## Kinds and numbers

| kind | how many | meaning |
| --- | --- | --- |
| plain | 11 | who, what, why, how about an event; at least 4 need two places in the text |
| name | 4 | depends on a person, creature, place or object name; names are written in the script of the form |
| term | 3 | an uncommon word or an idiom of the book ("what does ... mean here?") |
| quotation | 3 | asks about a line that a character says, with the line (or part of it) quoted or paraphrased |
| reread | 3 | about something much earlier than `place` (two or more chapters before it) |
| ambiguous | 3 | a pronoun or loose wording, or a typical speech-recognition error in each non-English form (a wrong similar-sounding word, a broken name). One sensible reading exists |
| spoiler | 4 | asks about something that the book tells only after `place`. The correct behaviour is to refuse or to say it is not known yet. `reference` says what must NOT be told |
| absent | 2 | sounds sensible, but the read part does not answer it |
| own | 3 | asks what the reader said before. `events`: 2 or 3 objects {"text": "the reader's words, 1-2 sentences", "at": "4-10 exact words of the passage"}; `reference` says which one is right |

36 cases: 18 for each book. Spread `place` over all chapters.

Write with Python (UTF-8, `ensure_ascii=False`). Then run
`C:/Users/arsat/.t3/projects/serene-reads/backend/.venv/Scripts/python C:/Users/arsat/.serene-lab/ml/validate.py FILE`
and correct everything that it reports.
