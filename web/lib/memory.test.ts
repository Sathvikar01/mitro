import { expect, it } from "vitest";

import { languageOf } from "./languages";
import { memoriesPath, readingOf, whyClosed } from "./memory";
import type { Memory } from "./types";

const memory = (more: Partial<Memory>) =>
  ({ status: "active", corrected: false, ...more }) as Memory;

it("says why a memory is not in use", () => {
  expect(whyClosed(memory({}))).toBeUndefined();
  expect(whyClosed(memory({ status: "retracted" }))).toBe("You took this back");
  expect(whyClosed(memory({ status: "superseded", corrected: true }))).toBe("You corrected this");
  expect(whyClosed(memory({ status: "superseded" }))).toBe("You said something newer");
});

it("asks for the page after the last memory, with the same filter", () => {
  expect(memoriesPath("closed", "")).toBe("/memories?part=closed");
  const last = memory({ id: "m9", updated_at: "2026-12-24T05:00:00.123456Z" });
  expect(memoriesPath("pages", "b1", last)).toBe(
    "/memories?part=pages&book_id=b1&before=2026-12-24T05%3A00%3A00.123456Z_m9",
  );
});

it("says nothing when everything is read", () => {
  expect(["idle", "done"].map((outcome) => readingOf(outcome).words)).toEqual(["", ""]);
});

it("has other words for each reason to wait, and says that nothing is lost", () => {
  const reasons = ["limited", "waiting", "failed"].map((outcome) => readingOf(outcome).words);
  expect(new Set([...reasons, readingOf("busy").words, readingOf("looking").words]).size).toBe(5);
  for (const words of reasons) expect(words).toContain("saved");
});

it("looks again only for a run that is about to end, and lets the reader try after a failure", () => {
  const next = ["idle", "done", "busy", "waiting", "limited", "failed"].map(
    (outcome) => readingOf(outcome).next,
  );
  expect(next).toEqual([
    "nothing",
    "nothing",
    "look again",
    "nothing",
    "nothing",
    "ask the reader",
  ]);
});

it("finds the language of the reader's words", () => {
  expect(["ಚಿಕ್ಕ ಉತ್ತರ", "छोटा उत्तर", "Short answers"].map(languageOf)).toEqual(["kn", "hi", "en"]);
});
