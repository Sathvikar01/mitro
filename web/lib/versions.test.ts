import { expect, it } from "vitest";

import type { Version } from "./types";
import { changeOf, daysOf, versionsPath } from "./versions";

const version = (more: Partial<Version>) =>
  ({
    id: "v",
    status: "superseded",
    change: "first",
    words: [{ created_at: "2026-12-01T06:00:00Z", chapter_title: "The Pool of Tears" }],
    understood: "Thinks that the guide lies.",
    mistaken: false,
    processed_at: "2026-12-01T09:00:00Z",
    closed_at: null,
    ...more,
  }) as Version;

it("shows the day of the words, and the day of the run only when it is another one", () => {
  expect(daysOf(version({}))).toEqual({ said: "1 December 2026, The Pool of Tears", read: null });
  const late = daysOf(version({ processed_at: "2026-12-09T09:00:00Z" }));
  expect(late).toEqual({
    said: "1 December 2026, The Pool of Tears",
    read: "Mitro read this on 9 December 2026.",
  });
});

it("keeps a correction of Mitro apart from a new opinion", () => {
  expect(changeOf(version({ change: "changed" }))).toBe("Then you said something newer");
  const fixed = version({ change: "corrected", processed_at: "2026-12-09T09:00:00Z" });
  expect(changeOf(fixed)).toBe("You corrected Mitro");
  expect(daysOf(fixed)).toEqual({ said: "1 December 2026", read: null });
});

it("says when a version was taken back", () => {
  const back = version({ status: "retracted", closed_at: "2026-12-12T09:00:00Z" });
  expect(changeOf(back)).toBe("First, and later took it back");
  expect(daysOf(back).read).toBe("You took it back on 12 December 2026.");
});

it("sends the limit of the open book", () => {
  expect(versionsPath("v")).toBe("/memories/v/versions");
  expect(versionsPath("v", { here: "b", up_to_seq: "20" })).toBe(
    "/memories/v/versions?here=b&up_to_seq=20",
  );
});
