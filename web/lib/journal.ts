import type { Highlight, History, PastQuestion, ReadingSession, Statement } from "./types";

export type Entry =
  | { type: "session"; id: string; at: string; item: ReadingSession }
  | { type: "question"; id: string; at: string; item: PastQuestion }
  | { type: "reflection"; id: string; at: string; item: Statement }
  | { type: "wish"; id: string; at: string; item: Statement }
  | { type: "highlight"; id: string; at: string; item: Highlight };

/** One list, newest first, of what was really recorded. Nothing is inferred or filled in. */
export function journal(history: History, only: Entry["type"] | "all"): Entry[] {
  const entries: Entry[] = [
    ...history.sessions.map((item) => entry("session", item.id, item.started_at, item)),
    ...history.questions.map((item) => entry("question", item.event_id, item.created_at, item)),
    ...history.reflections.map((item) => entry("reflection", item.event_id, item.created_at, item)),
    ...history.preferences
      .filter((item) => item.payload.preference === "in_own_words")
      .map((item) => entry("wish", item.event_id, item.created_at, item)),
    ...history.highlights.map((item) => entry("highlight", item.id, item.created_at, item)),
  ];
  return entries
    .filter((e) => only === "all" || e.type === only)
    .sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
}

function entry(type: Entry["type"], id: string, at: string, item: unknown): Entry {
  return { type, id, at, item } as Entry;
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
