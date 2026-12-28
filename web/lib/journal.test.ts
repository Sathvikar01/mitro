import { expect, it } from "vitest";

import { byDay, historyPath, journal, lasted, matchesEntry } from "./journal";
import { searchable } from "./search";
import type { History, ReadingSession } from "./types";

const session = (id: string, started_at: string, ended_at: string | null) =>
  ({ id, started_at, ended_at, last_activity_at: started_at }) as ReadingSession;

const history = {
  sessions: [session("s1", "2026-12-24T05:00:00Z", "2026-12-24T05:20:00Z")],
  questions: [{ event_id: "q1", created_at: "2026-12-25T05:00:00Z" }],
  reflections: [{ event_id: "r1", created_at: "2026-12-25T06:00:00Z" }],
  preferences: [
    { event_id: "p1", created_at: "2026-12-25T07:00:00Z", payload: { preference: "in_own_words" } },
  ],
  highlights: [{ id: "h1", created_at: "2026-12-24T05:10:00Z" }],
} as unknown as History;

it("puts all records in one list, newest first, grouped by day", () => {
  const days = byDay(journal([history]));
  expect(days.map((d) => d.entries.map((e) => e.id))).toEqual([
    ["p1", "r1", "q1"],
    ["h1", "s1"],
  ]);
});

it("puts an older page below, and joins the entries of one day", () => {
  const older = {
    sessions: [session("s0", "2026-12-24T04:00:00Z", null)],
    questions: [],
    reflections: [],
    preferences: [],
    highlights: [],
  } as unknown as History;
  const days = byDay(journal([history, older]));
  expect(days.map((d) => d.entries.map((e) => e.id))).toEqual([
    ["p1", "r1", "q1"],
    ["h1", "s1", "s0"],
  ]);
});

it("asks the server for one type and for the page after a mark", () => {
  expect(historyPath("all")).toBe("/history");
  expect(historyPath("highlight", { before: "2026-12-24T05:10:00+00:00_h1" })).toBe(
    "/history?type=highlight&before=2026-12-24T05%3A10%3A00%2B00%3A00_h1",
  );
  expect(historyPath("note", { limit: 3 })).toBe("/history?type=note&limit=3");
});

it("uses the last activity for a session without an end", () => {
  expect(lasted(history.sessions[0])).toBe("20 minutes");
  expect(lasted(session("s2", "2026-12-24T05:00:00Z", null))).toBe("less than a minute");
});

it("finds the title or chapter, ignoring case and curly apostrophes", () => {
  const entry = journal([history]).find((entry) => entry.type === "session");
  if (!entry || entry.type !== "session") throw new Error("Missing session");
  const test = {
    ...entry,
    item: { ...entry.item, book_title: "Alice’s Adventures", start_chapter: "The Pool of Tears" },
  };
  expect(matchesEntry(test, searchable("ALICE'S"))).toBe(true);
  expect(matchesEntry(test, "pool")).toBe(true);
  expect(matchesEntry(test, "s1")).toBe(false);
});
