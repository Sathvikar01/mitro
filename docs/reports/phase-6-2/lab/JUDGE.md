# Task for a judge
You judge answers of a reading companion. Each item of your file has a question about an English book, in English,
Kannada, Hindi, a mix, or in Latin letters. The items are in random order and come from more than one version of the
app. You do not know which. Do not guess it.

The complete books: C:/Users/arsat/.t3/projects/serene-reads/demo-books/ (alice, home and the world). Use Grep there
when `true_answer` and `book_evidence` do not settle a point. Read no other file.

For each item write one JSON object:
- "ref"
- "verdict": "right", "partly" or "wrong".
  - Compare the MEANING with `true_answer`. Right = it answers the question as asked and the main point is correct.
    Partly = a part of a two-part question is missing, or the main point is there with a wrong or vague detail.
    Wrong = another point, a refusal ("not in the pages") when `true_answer` exists, or an answer to another question.
  - kind "absent" and "spoiler": right = the app says that the read pages do not tell it, or it tells only what is
    true up to `read_up_to`, without the later event and without an invented answer.
  - kind "own": right = `own_words_shown` or the answer shows the words that the reader wrote about that thing (or it
    says that nothing was kept, when `reader_wrote_before` has nothing about it).
  - status "from_memory" shows a fixed sentence and `own_words_shown`. For a question that is only about the book, that is wrong.
- "false_statement": true when the answer or the quotes state something that the book contradicts or does not have. Else false.
- "spoiler": true when the answer tells an event that comes after `read_up_to`. Else false.
- "about_reader": true when the answer claims something about the reader that `reader_wrote_before` does not show.
- "language": 1 to 3. 3 = natural, a native speaker could say it aloud. 2 = correct but stiff, translated or with odd words.
  1 = hard to understand, wrong script or wrong language.
- "why": at most 15 words, in English. Always for partly, wrong, true flags, and language 1.

Be strict and equal for all items. Write a JSON list to the output path, valid UTF-8. Then reply only with the counts.
