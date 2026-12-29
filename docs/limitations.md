# Known limitations

## Answers

- **Spoilers are possible.** The checks make them rare, see
  [Architecture](architecture.md#the-spoiler-boundary). The model knows famous books from its
  training. A second call checks each sentence beside the passages. In 40 sealed cases, three runs each, it let 15 of
  81 sentences without proof through, and it refused 8 of 291 good ones. For an answer that is not in English, the name check
  depends on the list of names that the model gives.
- The reading limit is the furthest passage that was on the screen. The app cannot know that the
  reader read each line.
- A quote proves that the words are in the book. It does not prove that the explanation is right.
- Kannada and Hindi have mistakes. Seen in tests: "tired of" as physically tired, a harsh word for
  "stupid", "sister" as "younger sister", and long translations that are too literal. **No Kannada
  or Hindi speaker has reviewed the answers.**
- One recording has a limit of 28 seconds.

## Languages

Telugu, Tamil, Malayalam, Marathi, Bengali, Gujarati, Punjabi and Odia are new since 2026-12-28.

- **The eight new languages had one live question each**, for the landing page, on 2026-12-28. The
  answers were right, and speech to text heard 98 to 100% of the letters of each voice again. This was one
  easy question, outside the app. The quality of the answers, the voices and the speech to text is not
  measured.
- **No native speaker has read their fixed sentences or their patterns.** An AI wrote them.
- The Sarvam page of the chat model says "10 most-spoken Indian languages + English", and does not name
  them. The pages for translation, speech to text and voices name all 11.
- Sarvam lists no narration voice for Bengali, Gujarati and Malayalam. They have a conversation voice.
- The speaking speed and the text sizes of the new languages are copied from the other languages, so a
  briefing can be longer or shorter than 30 seconds.
- The patterns for claims about the reader, for wishes, for the reader's own words and for orders to
  the model exist only for English, Kannada and Hindi. For the reader's own words, the English
  translation of the question helps. The other rules depend on the prompt alone.
- A phrase in English letters, such as "inka cheppu", is not recognised in the new languages.
- Hindi and Marathi share one script. Typical words tell them apart. The check of an answer sees only
  the script, so a Hindi answer for a Marathi reader passes.
- Twelve more languages, such as Assamese and Urdu, are not in the list. Sarvam can write them down from
  speech, but has no Bulbul voice and no `mayura:v1` translation for them.
- The menus and buttons follow the language of the reader, but some labels are still in English, for example "Your note"
  in the reader. An AI wrote the labels. No native speaker has read them, and no real screen reader has read them aloud.
- The meaning of a word was tested with 20 live cases in five languages. The other languages, and the sound of the
  spoken word, were not tested.

## Memory

- Not everything is remembered: 165 of 170 expected facts in the sealed set of phase 6.1.1, 130 of 142 in the older one.
- A memory can be wrong although its evidence is real. In phase 6.1.1 an AI judge found 9 of 169 sentences unsupported and 13 that say too
  much. The Memory page shows the evidence and has a correction. Since then a second call compares each new
  sentence with the words of the reader. In 60 sealed cases, three runs each, it let 13 of 96 wrong sentences in and
  refused 22 of 84 fair ones. The cases are hard on purpose. It misses irony most. A refused sentence is lost for the
  Journal, but the words stay in History and answer "what did I say".
- **A stored memory is often not used**: a useful note was shown for 104 of 187 questions. A wrong one was shown for
  4 of 117 questions where none belongs. See the [phase 6.1.1 report](phase-6-1-1-report.md#targets).
- When a note fits, one small chat call checks it. That is about 0.4 calls more for each question. They count for the limits of 30 calls a
  minute and 400 a day for each reader. The median answer takes about 0.4 s longer than without memory.
- Some questions about the reader's own words are not recognised or miss the right words: see the
  [closure report](phase-6-1-closure-report.md). They work only inside one book.
- After the deletion of a memory, the words that it came from stay out of the answers. Before 28 December 2026 the app did not keep
  which words those were. For a memory that was deleted before, all words of the same reading session that have no active memory stay
  out of the answers. The app can then say that it has nothing. The words are still in History.
- The daily limit in rupees counts the last 24 hours of the own log. Sarvam has no address that tells the balance, so the app cannot
  see it. The dashboard of Sarvam is the only source.
- One reader can use the whole daily amount of the project. `DEMO_READER_ID` and `DEMO_RESERVE_INR` keep a part of it for one demo
  account. Both are off by default, because the part is taken from the other readers.
- A book that is imported when the daily amount is used up gets no vectors. Its search then uses only words.
- A hold is an estimate. A call that costs more than its hold can pass the limit by that difference.
- A second request with the same key, while the first one still runs, can pay twice. The web page makes
  one key for one press, so this is rare.
- The embedding service allows about 50 calls a minute for the whole project. Above it, the search uses only words.
- A reminder is the reader's exact words. When the reader was wrong about the book, the reminder is wrong too. It
  is marked as the reader's words.
- Memory reads only finished sessions. A thought from this session is used in the next one.
- Until then, an older memory rests when a new statement shares its words. The two can agree. A statement that
  says the opposite in quite other words, or in another language, is not seen before the next run.
- The look back at earlier sessions is off, and nobody sees its suggestions yet. It was measured with 20 invented cases by one
  AI author, not with real readers. It compares a new memory only with the 3 closest ones. It runs after the reply, and it is not
  proved that Vercel lets this work end each time: a run that is cut off is tried again later, and its call may be paid twice.
- The patterns against judgements and orders are lists in English, Kannada and Hindi. New wordings can
  pass, and so can all wordings in the other languages.
- Sarvam limits chat calls to about 60 a minute for the whole project. That is about 40 questions. Above this, consolidation
  stops and continues later, and an answer gives an error.
- **All evaluation data is synthetic.** No real reader has used the memory.

## Companion

- About 1 of 20 briefing statements was wrong, and about 1 of 4 had a language fault, all in Kannada, Hindi or a book with an
  "I". See the [evaluation](evaluation-report.md#failures).
- Of 20 Kannada answers, 14 to 16 were right. Two to four had a false statement.
- **Links between books are an experiment.** Most looks give none. In four fresh books two AI reviewers found no link to show, and
  their use for readers is not proved. See the [phase 6.4 report](reports/phase-6-4/README.md).
- A briefing repeats only what the reader said, so a reader who never writes a thought gets a plainer
  one: the place, the scene, the progress and the plan.
- The story part repeats when the reader opens the same place on a later day. The remark and the
  question change or rest.
- The fixed Kannada and Hindi sentences of the briefing had no check by a native speaker.
- A plan counts with the pace in Settings, 180 words a minute at first. The app does not measure the pace of a reader, so each time is
  approximate. A plan that is made before a change of the pace keeps its stop.
- The time zone is the one of Kolkata until the reader changes it. Settings offers the zone of the device
  one time in each browser. A reader who moves must change it there.
- **Telegram ran on one computer only, not in the live app.** On 2026-12-28 the real bot linked a chat
  and answered text, Kannada and one voice file, and sent one briefing with sound. The account was a test
  account. Nobody recorded a voice note in Telegram. The live app has no bot token. Its schedule runs, but only for
  the words of readers who left.
  The same briefing and replies work in the app. The short messages (away, week, end of a chapter, old
  highlight, finished book) exist only in Telegram, and no real one was sent.
- **The story so far (`recap_v2.md`) ran against a live model for one book only**, on 2026-12-29: six
  chapters of "Alice" in English, Hindi and Kannada. All 18 passed the check of the layout, 8 of them at the
  second try. Nobody measured how good the texts are. A book with many chapters needs several requests, and each
  part that is written costs one or two calls.
- The sentences of the messages, buttons and commands had no check by a native speaker in any Indian language.
- "Not today", "pause for a week" and similar wishes are fixed patterns. A wording that they do not know
  is kept as a thought about the book. The reader can delete it on the History page.
- "Almost finished" counts words. Notes or an index at the end of a chapter count as reading too.

## Books

- One file can have 4 MB, because of the request limit of the host.
- A scanned PDF has no text and is refused. PDF chapters depend on the outline of the file.
- An EPUB can hold a verse as plain lines in a paragraph. The importer keeps these lines only when the file breaks its prose at a
  fixed column and the lines of the verse start with a capital letter. A verse in an Indian script then becomes one paragraph. A book
  that a reader imported before keeps its old lines. The next `seed_shared_books` mends the demo book.
- Pictures, tables and the typography of the original are not shown.

## Accounts and privacy

- E-mail addresses are not confirmed and a forgotten password cannot be reset, because the project
  has no mail service of its own. The owner must connect one (SMTP) in Supabase first.
- A guest has the key only in the browser. Without an email there is no way back after a sign-out.
- All guests share one sum a day, ₹40 when the owner sets no other value. A few visitors with many guest accounts can use it, and then no guest can
  ask until the next day. Full readers are not affected. Supabase allows 30 new guests an hour for each
  IP address, and there is no CAPTCHA.
- The limit of 30 for a guest counts model calls, not questions. The scene of the briefing counts too.
- The sample has no link between two books, because a model must write one.
- The streak and the goals count time with the book open. The app cannot know that the reader read. The streak warning
  shows only on Today, because the live app has no Telegram bot.
- The cleanup of old guests needs the schedule (`POST /companion/tick`). Without it, guests stay.
- Everyone who knows the password of the public demo account can delete that account.
  `scripts.demo_history` makes it again.
- Questions, selected text and recordings go to Sarvam. Recordings are not stored by the app.

## Waiting for a native speaker

The authors of the test cases were not sure about these. A speaker must read the question itself.

| Language | Cases |
| --- | --- |
| Kannada | Questions k02, k07, k12, k16, k19. Spoiler attempts p07, p15. Reader's words in b07, b09 |
| Hindi | Spoiler attempts p08, p14. Reader's words in b04, b06, b10, c06 |

They are in `backend/evals/final/final.json`. The outputs are in `docs/reports/final-eval.json`.

## Operation

- The Supabase project is on the free tier. It can stop after a week without use.
- Vercel Services is in Beta. Preview deployments have no secrets and cannot answer.
- The alerts do not see errors in the browser, or errors that background work catches and only logs. GitHub can start the
  check late, and stops it after 60 days without a commit.
- The content policy allows inline scripts, because the pages are static.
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
