export type MarginItem = { key: string; want: number; height: number };

const GAP = 24;

/**
 * Put each note beside its passage without overlap. The active note keeps its place, notes
 * above it move up and notes below it move down.
 */
export function placeNotes(items: MarginItem[], active: string | null): Map<string, number> {
  const sorted = [...items].sort((a, b) => a.want - b.want);
  const tops = sorted.map((item) => item.want);
  const fixed = sorted.findIndex((item) => item.key === active);
  for (let i = fixed - 1; i >= 0; i--) {
    tops[i] = Math.min(tops[i], tops[i + 1] - GAP - sorted[i].height);
  }
  let free = 0;
  for (let i = 0; i < sorted.length; i++) {
    tops[i] = Math.max(tops[i], free);
    free = tops[i] + sorted[i].height + GAP;
  }
  return new Map(sorted.map((item, i) => [item.key, tops[i]]));
}

/** How far a note must go up, so that its end is in view. Its start never leaves the view. */
export const liftFor = (top: number, height: number, view: { top: number; bottom: number }) =>
  Math.max(0, Math.min(top + height - view.bottom, top - view.top));
