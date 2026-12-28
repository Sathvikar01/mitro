import type { Highlight, Passage, PickedText, Selection } from "./types";

export type Mark = { id: string; start: number; end: number; note: boolean; pending?: boolean };
export type Segment = { text: string; mark: Mark | null };

/** Cut one passage at every mark edge. Where marks overlap, the shorter one wins. */
export function segments(content: string, marks: Mark[]): Segment[] {
  const inside = marks
    .map((m) => ({ ...m, start: Math.max(0, m.start), end: Math.min(content.length, m.end) }))
    .filter((m) => m.start < m.end)
    .sort((a, b) => a.end - a.start - (b.end - b.start));
  const edges = new Set([0, content.length, ...inside.flatMap((m) => [m.start, m.end])]);
  const cuts = [...edges].sort((a, b) => a - b);
  return cuts.slice(1).map((end, i) => ({
    text: content.slice(cuts[i], end),
    mark: inside.find((m) => m.start <= cuts[i] && end <= m.end) ?? null,
  }));
}

/** The saved marks that share words with one mark, and this mark itself, in the order of the text. */
export function sharing(marks: Mark[], one: Mark): Mark[] {
  return marks
    .filter((m) => !m.pending && m.start < one.end && one.start < m.end)
    .sort((a, b) => a.start - b.start || b.end - a.end || a.id.localeCompare(b.id));
}

export const toMark = (h: Highlight): Mark => ({
  id: h.id,
  start: h.start_offset,
  end: h.end_offset,
  note: Boolean(h.note),
});

/** Remove the spaces at both ends, so that a highlight never starts on a blank. */
export function trimmed(content: string, start: number, end: number): [number, number] | null {
  while (start < end && /\s/.test(content[start])) start++;
  while (end > start && /\s/.test(content[end - 1])) end--;
  return start < end ? [start, end] : null;
}

/** The words at a place. A heading or a break has none, so the text after it speaks for it. */
export function wordsAt(passages: Passage[], id: string | null): string | undefined {
  const at = passages.findIndex((p) => p.id === id);
  if (at < 0) return undefined;
  return passages.slice(at).find((p) => p.kind === "text" || p.kind === "verse")?.content;
}

const MAX_SELECTIONS = 6;

/**
 * Turn the browser selection into offsets inside each passage. JavaScript string lengths are
 * UTF-16, the same unit that the server uses.
 */
export function pickedText(
  range: Range,
  root: HTMLElement,
  passages: Passage[],
): PickedText | null {
  const byId = new Map(passages.map((p) => [p.id, p]));
  const selections: Selection[] = [];
  const quotes: string[] = [];
  for (const element of root.querySelectorAll<HTMLElement>("[data-passage]")) {
    const passage = byId.get(element.dataset.passage!);
    if (!passage || passage.kind === "break" || !range.intersectsNode(element)) continue;
    const start = element.contains(range.startContainer)
      ? offsetIn(element, range.startContainer, range.startOffset)
      : 0;
    const end = element.contains(range.endContainer)
      ? offsetIn(element, range.endContainer, range.endOffset)
      : passage.content.length;
    const kept = trimmed(passage.content, start, end);
    if (!kept) continue;
    selections.push({ passage_id: passage.id, start_offset: kept[0], end_offset: kept[1] });
    quotes.push(passage.content.slice(...kept));
  }
  if (!selections.length || selections.length > MAX_SELECTIONS) return null;
  return { selections, quote: quotes.join("\n") };
}

function offsetIn(element: HTMLElement, node: Node, offset: number): number {
  const before = document.createRange();
  before.selectNodeContents(element);
  before.setEnd(node, offset);
  return before.toString().length;
}

/** A file can have the mark of a typewriter: "Alice's". A page prints it as "Alice’s". Never use it
 * on the text of a book: highlights count the exact letters. */
export const apostrophes = (text: string) => text.replace(/(?<=\p{L})'(?=\p{L})/gu, "’");

export const percentRead = (furthest: number | null, total: number) =>
  furthest ? Math.min(100, Math.max(1, Math.round((furthest / total) * 100))) : 0;
