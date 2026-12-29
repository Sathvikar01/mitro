import { expect, it, vi } from "vitest";

import { cheersDue, shownMilestones, STREAK_AFTER } from "./habits";
import type { Habits, Milestone } from "./types";

vi.mock("./supabase", () => ({ supabase: {} }));

const habits = (readToday: boolean, current: number, minutes: number, goal = 15): Habits => ({
  today: "2026-12-29",
  streak: {
    current,
    longest: current,
    read_today: readToday,
    at_risk: !readToday && current > 0,
    freezes: 0,
    freezes_most: 2,
    freeze_every: 7,
    frozen: [],
  },
  goal: { minutes, goal },
  year: { year: 2026, finished: 0, goal: 0 },
  milestones: [],
});
const none = { streak: false, goal: false };

it("cheers a longer streak once, after a short time on the page", () => {
  expect(cheersDue(habits(false, 4, 0), STREAK_AFTER - 5, none)).toEqual({});
  expect(cheersDue(habits(false, 4, 0), STREAK_AFTER, none)).toEqual({ streak: 5 });
  expect(cheersDue(habits(false, 4, 0), STREAK_AFTER, { ...none, streak: true })).toEqual({});
  expect(cheersDue(habits(true, 4, 0), STREAK_AFTER * 10, none)).toEqual({});
});

it("cheers the goal when the minutes of today pass it", () => {
  expect(cheersDue(habits(true, 1, 14), 59, none)).toEqual({});
  expect(cheersDue(habits(true, 1, 14), 60, none)).toEqual({ goal: 15 });
  // A goal that was met before the book opened is no news.
  expect(cheersDue(habits(true, 1, 20), 600, none)).toEqual({});
});

it("shows every reached milestone and the next one of each kind", () => {
  const step = (kind: Milestone["kind"], count: number, reached: boolean): Milestone => ({
    kind,
    count,
    now: reached ? count : 0,
    reached_on: reached ? "2026-12-28" : null,
  });
  const all = [
    step("streak", 3, true),
    step("streak", 7, false),
    step("streak", 14, false),
    step("books", 1, false),
    step("books", 3, false),
    step("hours", 1, true),
    step("hours", 5, false),
  ];
  expect(shownMilestones(all).map((one) => `${one.kind} ${one.count}`)).toEqual([
    "streak 3",
    "hours 1",
    "streak 7",
    "books 1",
    "hours 5",
  ]);
});
