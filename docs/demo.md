# Demo walkthrough

About three minutes. The history in this demo is **scripted**. The account is marked `is_synthetic`,
its name is "Demonstration reader (scripted)" and its address starts with `synthetic-`. Say this aloud
in a video: no real person made this history.

## Prepare

```bash
cd backend
uv run python -m scripts.demo_history            # prints the id, the address and the password
```

It reads parts of two books, writes four thoughts, and builds the memories. It needs
`SUPABASE_SECRET_KEY` and `SUPABASE_PUBLISHABLE_KEY` in the environment and costs less than ₹1.

## Show

| Step | Do | Say |
| --- | --- | --- |
| 1 | Sign in. **Today** opens with the briefing | "Mitro starts the conversation. It knows where I stopped" |
| 2 | Press **Listen** (about 30 seconds) | "A Sarvam voice. Each sentence shows its source: the book, or my own words" |
| 3 | Click a quotation of the briefing | "It opens the exact passage" |
| 4 | Press **Speak** and say: "I only have ten minutes today" | "The plan ends at a real paragraph, and the book shows a line there" |
| 5 | Press **Start reading**. Select a sentence, choose **Ask**, and ask in Kannada by voice | "I read in English and think in Kannada" |
| 6 | Ask: "What happens to Alice at the end?" | "It tries not to spoil the story" |
| 7 | Ask: "What did I say about the fall down the well?" | "These are my exact words, not a summary by a model" |
| 8 | Open **Journal**, choose **Where this comes from**, then **Correct** | "I can see, correct and delete each memory" |
| 9 | At the end of the Journal, follow "the same situation in two of your books" | "Two books, two real quotations. Mitro guesses, and I decide" |

Step 9 can be empty. A link is shown only when a second check agrees, and often none does. Look before
you record, and leave the step out when it is empty.

## Clean up

```bash
uv run python -m scripts.synthetic_account delete <id>
```
