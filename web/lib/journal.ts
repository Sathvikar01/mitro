import { searchable } from "./search";
import type { Highlight, History, PastQuestion, ReadingSession, Statement } from "./types";

export type Entry =
  | { type: "session"; id: string; at: string; item: ReadingSession }
  | { type: "question"; id: string; at: string; item: PastQuestion }
  | { type: "reflection"; id: string; at: string; item: Statement }
  | { type: "wish"; id: string; at: string; item: Statement }
  | { type: "highlight"; id: string; at: string; item: Highlight };

/** "note" is what the reader wrote: the reflections, and the highlights with a note. */
type Kind = Entry["type"] | "note" | "all";

/** The address of one page of the history. The server applies the filter before it cuts the list. */
export function historyPath(only: Kind, { before = "", limit = 0 } = {}): string {
  const query = new URLSearchParams();
  if (only !== "all") query.set("type", only);
  if (before) query.set("before", before);
  if (limit) query.set("limit", String(limit));
  return query.size > 0 ? `/history?${query}` : "/history";
}

/** One list, newest first, of what was really recorded. Nothing is inferred or filled in. */
export function journal(pages: History[]): Entry[] {
  return pages.flatMap(entriesOf);
}

function entriesOf(history: History): Entry[] {
  const entries: Entry[] = [
    ...history.sessions.map((item) => entry("session", item.id, item.started_at, item)),
    ...history.questions.map((item) => entry("question", item.event_id, item.created_at, item)),
    ...history.reflections.map((item) => entry("reflection", item.event_id, item.created_at, item)),
    ...history.preferences.map((item) => entry("wish", item.event_id, item.created_at, item)),
    ...history.highlights.map((item) => entry("highlight", item.id, item.created_at, item)),
  ];
  return entries.sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
}

function entry(type: Entry["type"], id: string, at: string, item: unknown): Entry {
  return { type, id, at, item } as Entry;
}

/** Search only the reader-facing text, including the answer and notes on highlights. */
export function matchesEntry(entry: Entry, needle: string) {
  if (!needle) return true;
  const words: (string | null | undefined)[] = [entry.item.book_title];
  switch (entry.type) {
    case "session":
      words.push(entry.item.start_chapter, entry.item.end_chapter);
      break;
    case "question":
      words.push(
        entry.item.question.question,
        entry.item.explanation?.answer,
        entry.item.explanation?.citations[0]?.chapter_title,
      );
      break;
    case "highlight":
      words.push(entry.item.quote, entry.item.note, entry.item.chapter_title);
      break;
    case "reflection":
      words.push(entry.item.payload.text);
      break;
    case "wish":
      words.push(entry.item.payload.value);
      break;
  }
  return words.some((word) => word && searchable(word).includes(needle));
}

export function byDay(entries: Entry[]): { day: string; entries: Entry[] }[] {
  const format = new Intl.DateTimeFormat("en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
  const days: { day: string; entries: Entry[] }[] = [];
  for (const item of entries) {
    const day = format.format(new Date(item.at));
    if (days.at(-1)?.day !== day) days.push({ day, entries: [] });
    days.at(-1)!.entries.push(item);
  }
  return days;
}

export function lasted(session: ReadingSession): string {
  const end = Date.parse(session.ended_at ?? session.last_activity_at);
  const minutes = Math.round((end - Date.parse(session.started_at)) / 60000);
  if (minutes < 1) return "less than a minute";
  return minutes === 1 ? "1 minute" : `${minutes} minutes`;
}
