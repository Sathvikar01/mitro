# Submission package

**Drafts. Nothing here is published or submitted.** The owner decides and sends.

## What is known about the event

Read on 2026-12-25 from https://www.sarvam.ai/year-end-hackathon and its registration page.

| Point | State |
| --- | --- |
| End | 12 AM IST on 30 December 2026, so 29 December is the last full day |
| Track | "Resolution 01 · Read More Books". One main track for each project |
| Product rule | At least one Sarvam product. This project uses five: chat, speech to text, text to speech, translation, embeddings |
| Team | At most 4 people. The Luma registration is closed: **the owner must confirm that they are registered** |
| Judging | 90% judges, 10% leaderboard |
| Leaderboard | "Keep your repo public, commit daily", and posts with @SarvamAI, @SarvamForDevs and #SarvamYearEndHackathon |
| Final form and full rules | Only on Discord, in #rules. **Not read, because it needs a personal login** |

## Decisions for the owner

1. Read #rules on Discord. Confirm the track, the form and the time.
2. Decide about the repository. It is private. Judges may need access, and the leaderboard asks for a
   public one. Before you make it public, replace the old Supabase keys
   ([key rotation](key-rotation.md)). A scan found no key in the git history.
3. Record a video with [the walkthrough](demo.md).
4. Send the form.

## Project text

**Name:** Serene Reads

**One line:** A reading companion that brings you back to your book, in Kannada, Hindi or English.

**Short text (about 100 words):**

> Many people in India read English books but think in another language. They stop at a hard page, and
> after a week they do not come back. Serene Reads helps at both moments. Ask about any passage by
> voice in Kannada, Hindi or English. The answer quotes the book and uses only the pages you have read. Each
> day, Serene opens with a 30-second audio briefing: where you stopped, what happened there, and
> something you said yourself. Say "I only have ten minutes" and it marks a stop that fits. It
> remembers your thoughts in your exact words, shows why, and lets you correct or delete each one.

**How Sarvam is used:**

| Product | Use |
| --- | --- |
| `sarvam-105b-conversations` | Answers with citations, briefings, memory proposals, links between books |
| `saaras:v4` | Voice questions and voice replies |
| `bulbul:v4-flash` | Spoken answers and the daily briefing |
| `mayura:v1` | Turns a Kannada or Hindi question into an English search |
| `embeddinggemma-2` | Finds passages and memories |

**What is different:**

- No model writes the reminders. They are the reader's exact words, or nothing.
- Every statement about the book has a quotation that code checks against the page.
- The search cannot return an unread page: this is a rule in the database query. More checks follow,
  because the model can know a famous book from its training.
- The measurements are in the repository, with the failures.

**Honest limits to say when asked:** all evaluation readers are synthetic, no speaker of Kannada or
Hindi has reviewed the answers, and nothing here proves that people read more.

## Posts (drafts)

**1**

> I read English books but I think in Kannada. So we built Serene Reads: ask about any page by voice in
> Kannada, Hindi or English. It quotes the book, and it uses only the pages you have read.
> Built with @SarvamAI @SarvamForDevs #SarvamYearEndHackathon

**2**

> "I only have ten minutes today." Serene Reads marks a stop that fits, and tomorrow it tells you where
> you were in a 30-second voice briefing, with something you said yourself.
> @SarvamAI @SarvamForDevs #SarvamYearEndHackathon

**3**

> Our AI once turned a reader's grandfather into a grandmother. So now no model may write a
> reminder: Serene shows your exact words, or nothing.
> @SarvamAI @SarvamForDevs #SarvamYearEndHackathon

Post 1 speaks for the owner ("I think in Kannada"). Change it if that is not true.
