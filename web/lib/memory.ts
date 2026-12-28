import type { Evidence, Memory } from "./types";

/** The journal, what the reader wants from the answers, and what answers do not use any more. */
export type Part = "pages" | "wishes" | "closed";
export const PAGE = 100; // The server gives at most this many.

/** The address of one page of the memories. `last` is the end of the page before it. */
export function memoriesPath(part: Part, book: string, last?: Memory): string {
  const query = new URLSearchParams({ part });
  if (book) query.set("book_id", book);
  if (last) query.set("before", `${last.updated_at}_${last.id}`);
  return `/memories?${query}`;
}

/** Why answers no longer use a memory. The reader sees it, and can delete the memory. */
export function whyClosed(memory: Memory): string | undefined {
  if (memory.status === "active") return undefined;
  if (memory.status === "retracted") return "You took this back";
  return memory.corrected ? "You corrected this" : "You said something newer";
}

/** What the journal says about the latest words, and what happens next. The words are always saved. */
type Reading = { words: string; next: "nothing" | "look again" | "ask the reader" };
const READINGS: Record<string, Reading> = {
  looking: { words: "Looking at your latest reading…", next: "nothing" },
  // Another window, or the end of a session, reads the same words now.
  busy: {
    words: "Mitro is still reading your latest words. They come to this page when it is done.",
    next: "look again",
  },
  limited: {
    words:
      "Mitro has reached its limit for now, so your latest words are not on this page yet. They are saved, and Mitro reads them on a later visit. You do not need to do anything.",
    next: "nothing",
  },
  waiting: {
    words:
      "Mitro could not read your latest words a few times, so it rests for some hours. They are saved, and it tries again on a later visit. You do not need to do anything.",
    next: "nothing",
  },
  failed: {
    words: "Mitro could not look at your latest reading. Your words are saved.",
    next: "ask the reader",
  },
};
const FINISHED: Reading = { words: "", next: "nothing" };

/** `outcome` is an answer of the server, or "looking" while it is on its way. */
export const readingOf = (outcome: string) => READINGS[outcome] ?? FINISHED;

const DID: Record<Evidence["type"], string> = {
  QUESTION_ASKED: "You asked",
  REFLECTION_RECORDED: "You wrote a reflection",
  ANNOTATION_CREATED: "You wrote a note",
  PASSAGE_HIGHLIGHTED: "You highlighted",
  PREFERENCE_STATED: "You told Mitro",
  MEMORY_CORRECTED: "You corrected Mitro",
};
export const whatYouDid = (event: Evidence) => DID[event.type];

/** The newest words of the reader behind a memory. The stored sentence is only a summary of them. */
export function ownWords(memory: Memory): string {
  const words = memory.evidence.flatMap((event) => (event.words ? [event.words] : []));
  return words.at(-1) ?? memory.text;
}

/** The journal, newest first, one part for each month. */
export function byMonth(memories: Memory[]): { month: string; memories: Memory[] }[] {
  // Made here and not at import: the first formatter is slow, and most pages do not need it.
  const month = new Intl.DateTimeFormat("en-IN", { month: "long", year: "numeric" });
  const months: { month: string; memories: Memory[] }[] = [];
  const sorted = [...memories].sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at));
  for (const memory of sorted) {
    const name = month.format(new Date(memory.updated_at));
    if (months.at(-1)?.month !== name) months.push({ month: name, memories: [] });
    months.at(-1)!.memories.push(memory);
  }
  return months;
}
