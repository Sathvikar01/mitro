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
