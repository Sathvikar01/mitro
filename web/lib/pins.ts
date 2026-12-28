import type { Memory } from "./types";

// The same limits are in backend/mitro/memory/wishes.py, which refuses more.
export const MOST_PINS = 3;
export const PIN_CHARACTERS = 600;

/** The pinned wishes in the order of the reader, and the space that is left. */
export function pinsOf(wishes: Memory[]) {
  const pinned = wishes.filter(({ pin }) => pin !== null).sort((a, b) => a.pin! - b.pin!);
  const used = pinned.reduce((sum, { text }) => sum + [...text].length, 0);
  return { pinned, used, left: PIN_CHARACTERS - used };
}

/** Why one more wish does not fit, or null. */
export function whyNoPin({ pinned, left }: ReturnType<typeof pinsOf>, text: string): string | null {
  if (pinned.length >= MOST_PINS) return `${MOST_PINS} wishes are pinned already. Unpin one first.`;
  const over = [...text].length - left;
  if (over > 0) return `This is ${over} characters too long for the space that is left.`;
  return null;
}

/** The choice of the answer language has its own setting, so it cannot be pinned. */
export const canPin = (memory: Memory) =>
  memory.kind === "preference" && memory.evidence.some(({ words }) => words);

/** `list` with the wish at `from` one place higher or lower. */
export function moved<T>(list: T[], from: number, by: 1 | -1): T[] {
  const next = [...list];
  [next[from], next[from + by]] = [next[from + by], next[from]];
  return next;
}
