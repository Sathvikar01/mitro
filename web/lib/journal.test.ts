import { expect, it } from "vitest";

import { byDay, journal, lasted } from "./journal";
import type { History, ReadingSession } from "./types";

const session = (id: string, started_at: string, ended_at: string | null) =>
  ({ id, started_at, ended_at, last_activity_at: started_at }) as ReadingSession;

const history = {
  sessions: [session("s1", "2026-12-24T05:00:00Z", "2026-12-24T05:20:00Z")],
  questions: [{ event_id: "q1", created_at: "2026-12-25T05:00:00Z" }],
  reflections: [{ event_id: "r1", created_at: "2026-12-25T06:00:00Z" }],
  preferences: [
    { event_id: "p1", created_at: "2026-12-25T07:00:00Z", payload: { preference: "in_own_words" } },
    {
      event_id: "p2",
      created_at: "2026-12-25T07:01:00Z",
      payload: { preference: "answer_language" },
    },
  ],
  highlights: [{ id: "h1", created_at: "2026-12-24T05:10:00Z" }],
} as unknown as History;

it("puts all records in one list, newest first, grouped by day", () => {
  const days = byDay(journal(history, "all"));
  expect(days.map((d) => d.entries.map((e) => e.id))).toEqual([
    ["p1", "r1", "q1"],
    ["h1", "s1"],
  ]);
});

it("shows only the chosen type", () => {
  expect(journal(history, "highlight").map((e) => e.id)).toEqual(["h1"]);
});

it("uses the last activity for a session without an end", () => {
  expect(lasted(history.sessions[0])).toBe("20 minutes");
  expect(lasted(session("s2", "2026-12-24T05:00:00Z", null))).toBe("less than a minute");
});
