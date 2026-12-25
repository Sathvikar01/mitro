# Known limitations

## Answers

- **Spoilers are possible.** The checks make them rare, see
  [Architecture](architecture.md#the-spoiler-boundary). The model knows famous books from its
  training. A spoiler without a new name passes. For Kannada and Hindi the name check depends on the
  list of names that the model gives.
- The reading limit is the furthest passage that was on the screen. The app cannot know that the
  reader read each line.
- A quote proves that the words are in the book. It does not prove that the explanation is right.
- Kannada and Hindi have mistakes. Seen in tests: "tired of" as physically tired, a harsh word for
  "stupid", "sister" as "younger sister", and long translations that are too literal. **No Kannada
  or Hindi speaker has reviewed the answers.**
- One recording has a limit of 28 seconds.

## Memory

- Some statements are not remembered. In the frozen evaluation 5 or 6 of 28 expected facts are missing.
- A memory can be wrong although its evidence is real. A judge found 4 of 65, for example a thought
  about Alice that was given to the reader. The Memory page shows the evidence and has a correction.
- A stored memory is not always used. Of 16 that were needed and stored, 12 were used. The recall
  limits also let some memories through that do not help, see
  [Architecture](architecture.md#recall).
- Answers with memory had more mistakes about the book than answers without it (11 and 7 of 30). The
  sample is small. Nobody has examined the reason.
- Memory reads only finished sessions. A thought from this session is used in the next one.
- The patterns against judgements and orders are lists in three languages. New wordings can pass.
- Sarvam limits chat calls to about 60 a minute for the whole project. Above this, consolidation
  stops and continues later, and an answer gives an error.
- **All evaluation data is synthetic.** No real reader has used the memory.

## Books

- One file can have 4 MB, because of the request limit of the host.
- A scanned PDF has no text and is refused. PDF chapters depend on the outline of the file.
- Pictures, tables and the typography of the original are not shown.

## Accounts and privacy

- E-mail addresses are not confirmed and a forgotten password cannot be reset, because the project
  has no mail service of its own.
- A reader can delete books, single events and the history, but not the account.
- Questions, selected text and recordings go to Sarvam. Recordings are not stored by the app.

## Operation

- The Supabase project is on the free tier. It can stop after a week without use.
- Vercel Services is in Beta. Preview deployments have no secrets and cannot answer.
- Cost is computed from list prices, and is not an invoice. For speech to text it uses the length
  that the browser reports. The chat price is not certain, see [Audit](audit.md#2-sarvam-services).
- The app needs a connection to open a chapter and to ask. A place that cannot be saved stays on the
  device for a day and is sent at the next visit.

## Tests

- Automated tests use **mocked** Sarvam services. They prove the behaviour of the app, not the
  quality or speed of the models.
- The voice in the live tests is made by Bulbul. A human voice, an accent or a noisy room was not
  tested.
- Phone tests used a phone-size browser, and no real phone. Safari was not tested.
- The audit compared retrieval methods with a Python BM25, not with the SQL of the product.
