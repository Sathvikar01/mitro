import type { Habits, Milestone } from "./types";

/** Seconds on the page before the day counts. The server counts the day from the first session. */
export const STREAK_AFTER = 30;

/** What to say after `seen` seconds of reading, from the habits as they were when the book opened. */
export function cheersDue(
  first: Habits,
  seen: number,
  said: { streak: boolean; goal: boolean },
): { streak?: number; goal?: number } {
  const due: { streak?: number; goal?: number } = {};
  if (!said.streak && !first.streak.read_today && seen >= STREAK_AFTER)
    due.streak = first.streak.current + 1;
  const before = first.goal.minutes * 60;
  const goal = first.goal.goal * 60;
  if (!said.goal && goal > 0 && before < goal && before + seen >= goal) due.goal = first.goal.goal;
  return due;
}

/** Every milestone reached, then the next one of each kind with how far the reader is. */
export function shownMilestones(all: Milestone[]): Milestone[] {
  const reached = all.filter((one) => one.reached_on);
  const next = (["streak", "books", "hours"] as const)
    .map((kind) => all.find((one) => one.kind === kind && !one.reached_on))
    .filter((one): one is Milestone => Boolean(one));
  return [...reached, ...next];
}
