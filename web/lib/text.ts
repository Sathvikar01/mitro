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

/** A run of letters or signs. In a script of India the vowel signs and joiners belong to the letter. */
type Piece = { start: number; end: number; word: boolean };
const LETTERS =
  /[\p{L}\p{M}\p{N}\u00ad\u200c\u200d]+(?:['’][\p{L}\p{M}\p{N}\u00ad\u200c\u200d]+)*/gu;
/** "rabbit-hole" is one word. Two hyphens in a row are a dash. */
const HYPHEN = /[-\u2010\u2011]/;

const splitter =
  typeof Intl !== "undefined" && "Segmenter" in Intl
    ? new Intl.Segmenter("en", { granularity: "word" })
    : null;

function piecesOf(content: string, words: Intl.Segmenter | null): (at: number) => Piece {
  if (!words) {
    const runs = [...content.matchAll(LETTERS)];
    return (at) => {
      const run = runs.find((r) => r.index <= at && at < r.index + r[0].length);
      if (run) return { start: run.index, end: run.index + run[0].length, word: true };
      return { start: at, end: at + 1, word: false };
    };
  }
  const all = words.segment(content);
  return (at) => {
    const { index, segment, isWordLike } = all.containing(at)!;
    // Some old files print italics as "_never_". The lines are not a part of the word.
    const before = /^_*/.exec(segment)![0].length;
    const after = isWordLike ? /_*$/.exec(segment)![0].length : 0;
    return {
      start: index + (isWordLike ? before : 0),
      end: index + segment.length - after,
      word: Boolean(isWordLike),
    };
  };
}

/**
 * Move both ends out to the edges of their words. A finger or a mouse often stops inside a word, and
 * "gl" for "gloves" is a wrong question and a wrong highlight.
 */
export function wholeWords(
  content: string,
  start: number,
  end: number,
  words: Intl.Segmenter | null = splitter,
): [number, number] {
  const pieceAt = piecesOf(content, words);
  const wordAt = (at: number): Piece => {
    let piece = pieceAt(at);
    if (!piece.word && HYPHEN.test(content[at]) && at > 0 && at + 1 < content.length) {
      const before = pieceAt(at - 1);
      if (before.word && pieceAt(at + 1).word) piece = before;
    }
    if (!piece.word) return piece;
    let { start, end } = piece;
    while (start > 1 && HYPHEN.test(content[start - 1]) && pieceAt(start - 2).word)
      start = pieceAt(start - 2).start;
    while (end + 1 < content.length && HYPHEN.test(content[end]) && pieceAt(end + 1).word)
      end = pieceAt(end + 1).end;
    return { start, end, word: true };
  };
  return [Math.min(start, wordAt(start).start), Math.max(end, wordAt(end - 1).end)];
}

const SHORT = 40;
const LONG = 160;

/** A sentence near a place that is good for a first question: one thought, and not too long. */
export function firstSentence(
  passages: Passage[],
  from: number,
): { id: string; start: number; end: number } | null {
  const passage = passages.find(
    (p) => p.seq >= from && p.kind === "text" && p.content.length >= SHORT,
  );
  if (!passage) return null;
  const { id, content } = passage;
  const ends = [...content.matchAll(/[.!?।]["”’)]*(?=\s|$)/g)].map((m) => m.index + m[0].length);
  let end = ends.find((at) => at >= SHORT) ?? content.length;
  if (end > LONG) {
    // An old sentence can fill the page. Then its first thought is enough.
    const start = content.slice(0, LONG);
    const pause = [...start.matchAll(/[,;:](?=\s)|--|—/g)].map((m) => m.index);
    end = pause.findLast((at) => at >= SHORT) ?? start.lastIndexOf(" ");
    if (end < 1) end = LONG;
  }
  const kept = trimmed(content, 0, end);
  return kept && { id, start: kept[0], end: kept[1] };
}

/** The place of these letters on the page. The text of a passage can stand in many parts. */
export function rangeOf(element: HTMLElement, start: number, end: number): Range {
  const range = document.createRange();
  const parts = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
  let before = 0;
  for (let part = parts.nextNode() as Text | null; part; part = parts.nextNode() as Text | null) {
    const after = before + part.length;
    if (before <= start && start < after) range.setStart(part, start - before);
    if (before < end && end <= after) range.setEnd(part, end - before);
    before = after;
  }
  return range;
}

/** The words at a place. A heading or a break has none, so the text after it speaks for it. */
export function wordsAt(passages: Passage[], id: string | null): string | undefined {
  const at = passages.findIndex((p) => p.id === id);
  if (at < 0) return undefined;
  return passages.slice(at).find((p) => p.kind === "text" || p.kind === "verse")?.content;
}

const MAX_SELECTIONS = 6;

/**
 * Turn the browser selection into offsets inside each passage, with full words. JavaScript string lengths are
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
    const inside = trimmed(passage.content, start, end);
    if (!inside) continue;
    const kept = wholeWords(passage.content, ...inside);
    selections.push({ passage_id: passage.id, start_offset: kept[0], end_offset: kept[1] });
    quotes.push(passage.content.slice(...kept));
  }
  if (!selections.length || selections.length > MAX_SELECTIONS) return null;
  return { selections, quote: quotes.join("\n") };
}

const MAX_WORDS = 3; // The server has the same limits.
const MAX_WORD_CHARS = 48;

/** A few words of one passage: the small card can give their meaning. */
export const isFewWords = ({ selections, quote }: PickedText) =>
  selections.length === 1 &&
  quote.length <= MAX_WORD_CHARS &&
  quote.trim().split(/\s+/).length <= MAX_WORDS;

/**
 * The name in the selected words, or null. A capital can also be the start of a sentence, so the
 * chapter must have the same words after a small letter or a comma somewhere.
 */
export function nameIn(picked: PickedText, passages: Passage[]): string | null {
  if (!isFewWords(picked)) return null;
  const name = picked.quote.trim().replace(/['’]s$/, "");
  if (!/^\p{Lu}[\p{L}'’-]+\.?(?:\s\p{Lu}[\p{L}'’-]+\.?)*$/u.test(name)) return null;
  const inside = new RegExp(
    `[\\p{Ll},;]\\s+${name.replace(/[.\-]/g, "\\$&").replace(/\s/g, "\\s+")}(?!\\p{L})`,
    "u",
  );
  return passages.some((p) => p.kind === "text" && inside.test(p.content)) ? name : null;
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
