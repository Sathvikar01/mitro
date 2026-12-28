import type { Evidence, Language, Memory, MemoryKind } from "./types";

export const inUse = (memories: Memory[], kind: MemoryKind) =>
  memories.filter((memory) => memory.status === "active" && memory.kind === kind);

/** Memories that answers no longer use. The reader can see why, and can delete them. */
export function notInUse(memories: Memory[]): { memory: Memory; reason: string }[] {
  const newer = new Map(memories.flatMap((m) => (m.supersedes_id ? [[m.supersedes_id, m]] : [])));
  return memories
    .filter((memory) => memory.status !== "active")
    .map((memory) => {
      if (memory.status === "retracted") return { memory, reason: "You took this back" };
      const next = newer.get(memory.id);
      // A newer version keeps the older evidence, so an earlier correction is there too.
      const before = new Set(memory.evidence.map((event) => event.event_id));
      const corrected = next?.evidence.some(
        (event) => event.type === "MEMORY_CORRECTED" && !before.has(event.event_id),
      );
      return { memory, reason: corrected ? "You corrected this" : "You said something newer" };
    });
}

/** The latest words are saved, but Mitro could not read them now: no answer, or a daily limit. */
export const stillWaits = (outcome: string) => ["failed", "waiting", "limited"].includes(outcome);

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

/** The language for the browser and the screen reader. Memories keep the reader's language. */
export function languageOf(text: string): Language {
  if (/[\u0c80-\u0cff]/.test(text)) return "kn";
  return /[\u0900-\u097f]/.test(text) ? "hi" : "en";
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
