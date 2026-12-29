# Demo walkthrough

About three minutes. The history in this demo is **scripted**. The account is marked `is_synthetic`,
its name is "Demonstration reader (scripted)" and its address is `reader@example.test`. Say this aloud
in a video: no real person made this history.

## The sample for each visitor

**Try the sample** on the site needs no account. It makes a guest and calls `POST /sample`, which writes
almost the same script into the private account of that visitor. It makes no model call. Its memories are the exact
words of the script, its two answers were recorded from Mitro, and it has no link between books. The
script is in `backend/mitro/memory/sample.py`.

The steps below are for the shared account, with a history that the models worked on. Without its password, use **Try the
sample**: only step 9 is not possible there.

## Prepare

```bash
cd backend
uv run python -m scripts.demo_history            # fills the account when it is empty
uv run python -m scripts.demo_history --reset    # deletes its history and fills it again
```

It reads parts of two books, writes thoughts and notes, asks three questions and builds the memories. It
needs `SUPABASE_PUBLISHABLE_KEY` and `ADMIN_DATABASE_URL` in `.env` and costs about ₹1. Every visitor uses
this one account, so run it with `--reset` before you show it. Each reader has `DAILY_CALL_LIMIT` calls in
24 hours: all visitors of the demo share that number too.

## Show

| Step | Do | Say |
| --- | --- | --- |
| 1 | Sign in to the shared account. **Today** opens with the briefing, the streak and the goals | "Mitro starts the conversation. It knows where I stopped" |
| 2 | Press **Listen to your briefing** (about 30 seconds) | "A Sarvam voice. Each sentence shows its source: the book, or my own words" |
| 3 | Click a quotation of the briefing | "It opens the exact passage" |
| 4 | Press **Speak** and say: "I only have ten minutes today" | "The plan ends at a real paragraph, and the book shows a line there" |
| 5 | Press **Start reading**. Select a sentence, choose **Ask**, and ask in Kannada by voice | "I read in English and think in Kannada" |
| 6 | Ask: "What happens to Alice at the end?" | "It tries not to spoil the story" |
| 7 | Ask: "What did I say about the fall down the well?" | "These are my exact words, not a summary by a model" |
| 8 | Open **Journal**, choose **Source and changes**, then **Correct** | "I can see, correct and delete each memory" |
| 9 | In the Journal, choose **Connections** | "Two books, two real quotations. Mitro guesses, and I decide" |

Step 9 can be empty. A link is shown only when a second check agrees, and often none does. Look before
you record, and leave the step out when it is empty.

## Clean up

```bash
uv run python -m scripts.demo_history --reset
```
