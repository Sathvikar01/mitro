import type { Evidence, Language, Memory, MemoryKind } from "./types";

export const KINDS: { id: MemoryKind; name: string; about: string }[] = [
  { id: "preference", name: "How you like it", about: "What you asked for, in your words" },
  { id: "semantic", name: "What you think", about: "Your own views and links to your life" },
  { id: "episodic", name: "What you did", about: "Moments from your reading" },
];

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
      const corrected = next?.evidence.some((event) => event.type === "MEMORY_CORRECTED");
      return { memory, reason: corrected ? "You corrected this" : "You said something newer" };
    });
}

const DID: Record<Evidence["type"], string> = {
  QUESTION_ASKED: "You asked",
  REFLECTION_RECORDED: "You wrote a reflection",
  ANNOTATION_CREATED: "You wrote a note",
  PASSAGE_HIGHLIGHTED: "You highlighted",
  PREFERENCE_STATED: "You told Serene",
  MEMORY_CORRECTED: "You corrected Serene",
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
