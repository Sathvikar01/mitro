# Companion API

Routes of phases 3 and 4, under `/api/v1`. All need the reader's token, except the last two.

| Route | Result |
| --- | --- |
| `GET /companion/today?book_id=` | `Today`, see below. Without `book_id`: the open book that was read last. No model call |
| `POST /companion/briefing` `{book_id?, story?}` | `Briefing`. Makes it when none fits the present place, day and language. A model writes the story part at most once a day for each book, and again only with `story: true`. A limit or a failure gives a briefing without the story part; only `story: true` shows the 429. 409 `nothing_to_brief` when no book is open |
| `PUT /companion/briefing/hidden` `{book_id, hidden}` | 204. Hides the briefing of this book for today, or shows it again |
| `POST /companion/briefings/{id}/audio` | `audio/mpeg`. Made once, then kept with the briefing |
| `POST /companion/recap` `{book_id?}` | `Recap`: the story up to the furthest page. Each part of the book is written once for each language and then kept. One request writes at most 8 new parts, the newest first; `more: true` means that another request writes the rest. 409 `nothing_to_retell` before the first pages, 429 at a limit, 503 `recap_unavailable` when no text passed the checks |
| `POST /companion/replies` `{text, book_id, input_mode, transcript_event_id?, idempotency_key}` | `Reply`. For voice, call `/books/{id}/transcriptions` first |
| `GET /companion/habits` | `Habits`: streak, freezes, today's goal, the goal of the year and milestones. Counted again from the sessions at each request |
| `GET /companion/settings` | `Settings` |
| `PATCH /companion/settings` | any of `push_enabled, brief_at, timezone, daily_minutes, words_per_minute, yearly_books, answer_language, dreams_enabled, pause_days` → `Settings`. `yearly_books` 0 to 366 is the goal of books for this year, 0 is no goal. `dreams_enabled: false`: Mitro reads the reader's words only while they use the app. `words_per_minute` 60 to 400 is the pace for plans and for the time that is left. `pause_days` 1 to 30: no message for so many days, and today is the first. 0 ends the pause |
| `POST /companion/telegram/link` | `{url, expires_at}`. 409 `telegram_unavailable` when no bot is configured. 403 `account_needed` for a guest |
| `DELETE /companion/telegram` | 204. Ends the link and the messages |
| `GET /connections` | `Connection[]`, newest first, only active ones |
| `POST /connections/refresh` | `{outcome: "found" \| "none" \| "idle"}` |
| `POST /connections/{id}/dismissal` | 204. The same pair is never shown again, also when the attached memory is deleted later |
| `POST /companion/tick` | for the schedule, `Authorization: Bearer <CRON_SECRET>` → `{sent, failed, dreams}`. First the messages that are due, then the words of readers who left. `dreams` counts these readers. Without a bot, the first two are 0. It can take 120 seconds. It also deletes at most 20 guests who did nothing for 30 days, and it never dreams for a guest |
| `POST /telegram/webhook` | for Telegram, with its secret header |

```ts
type Language = "en" | "kn" | "hi" | "te" | "ta" | "ml" | "mr" | "bn" | "gu" | "pa" | "or";
type Briefing = {
  id: string; book_id: string; book_title: string; language: Language;
  current_seq: number; created_at: string; audio_seconds: number | null;
  parts: BriefingPart[];               // in spoken order
  story: "ready" | "available" | "none"; // available: the reader can ask for the story part
};
type BriefingPart =
  | { kind: "place"; text: string; evidence: { chapter_title: string; seq: number } }
  | { kind: "scene"; text: string; evidence: { quotes: { seq: number; quote: string }[] } }
  | { kind: "memory"; text: string; evidence: { memory_id: string } }
  | { kind: "question"; text: string; evidence: null }   // an open question, the reason to go on
  | { kind: "line"; text: string; evidence: { quotes: { seq: number; quote: string }[] } }   // no story part: the words at the place
  | { kind: "progress"; text: string; evidence: { chapter: number; chapters: number; percent: number } }
  | { kind: "plan"; text: string; evidence: { minutes: number; words_left: number; asked: boolean } }
  | { kind: "time"; text: string; evidence: { words: number; minutes: number } };   // only in old briefings
type Plan = { book_id: string; minutes: number; from_seq: number; to_seq: number; words: number;
  ends_chapter: boolean; chapter_title: string };
type Today = {
  book: { id: string; title: string } | null;   // the open book, read last
  briefing: Briefing | null;                     // only when it still fits
  hidden: boolean;                               // the reader hid it for today
  plan: Plan | null;                             // made today
  week: { days: boolean[]; minutes: number };    // last 7 local days, oldest first, today last
  connections: Connection[];                     // at most 1
};
type Recap = { book_id: string; book_title: string; language: Language; more: boolean;
  chapters: { chapter: number; title: string; text: string; quotes: { seq: number; quote: string }[] }[] };
type Reply =
  | { kind: "recap"; text: string; recap: Recap }
  | { kind: "plan"; text: string; plan: Plan }
  | { kind: "answer"; text: string; answer: Answer }   // Answer = the response of /questions
  | { kind: "noted" | "help"; text: string }              // help: a command that Mitro does not know
  | { kind: "paused" | "quiet" | "resumed"; text: string };   // messages: off, quiet for some days, on
type Settings = { push_enabled: boolean; brief_at: string /* "08:00" */; timezone: string;
  daily_minutes: number; words_per_minute: number; yearly_books: number; answer_language: Language;
  dreams_enabled: boolean;                       // on at first
  paused_until: string | null;                   // "2027-01-03": the first day with messages again
  telegram: { available: boolean; linked: boolean } };
type Habits = { today: string;
  streak: { current: number; longest: number; read_today: boolean; at_risk: boolean;
    freezes: number; freezes_most: 2; freeze_every: 7; frozen: string[] };  // frozen: last 7 days
  goal: { minutes: number; goal: number };       // today, against daily_minutes
  year: { year: number; finished: number; goal: number };
  milestones: { kind: "streak" | "books" | "hours"; count: number; now: number;
    reached_on: string | null }[] };
type Connection = { id: string; explanation: string | null; note: string | null; memory_id: string | null;
  language: string; created_at: string;
  a: Side; b: Side };
type Side = { book_id: string; book_title: string; chapter_title: string; seq: number; quote: string };
```
