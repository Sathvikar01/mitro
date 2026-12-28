import { expect, it } from "vitest";

import { languageOf } from "./languages";
import { memoriesPath, stillWaits, whyClosed } from "./memory";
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

it("knows when the latest words still wait to be read", () => {
  expect(["failed", "waiting", "limited"].map(stillWaits)).toEqual([true, true, true]);
  expect(["done", "idle", "busy"].map(stillWaits)).toEqual([false, false, false]);
});

it("finds the language of the reader's words", () => {
  expect(["ಚಿಕ್ಕ ಉತ್ತರ", "छोटा उत्तर", "Short answers"].map(languageOf)).toEqual(["kn", "hi", "en"]);
});
