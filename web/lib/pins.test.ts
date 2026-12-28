import { expect, it } from "vitest";

import { canPin, moved, pinsOf, whyNoPin } from "./pins";
import type { Memory } from "./types";

const wish = (id: string, text: string, pin: number | null = null) =>
  ({ id, text, pin, kind: "preference", evidence: [{ words: text }] }) as Memory;

it("keeps the order of the reader and counts the space by letter, not by byte", () => {
  const { pinned, used, left } = pinsOf([wish("b", "ಚಿಕ್ಕ", 2), wish("c", "x"), wish("a", "😀", 1)]);
  expect(pinned.map(({ id }) => id)).toEqual(["a", "b"]);
  expect([used, left]).toEqual([6, 594]);
});

it("says before saving why a wish does not fit", () => {
  const long = pinsOf([wish("a", "x".repeat(400), 1)]);
  expect(whyNoPin(long, "x".repeat(200))).toBeNull();
  expect(whyNoPin(long, "x".repeat(230))).toContain("30 characters too long");
  const full = pinsOf(["a", "b", "c"].map((id, i) => wish(id, "x", i + 1)));
  expect(whyNoPin(full, "x")).toContain("Unpin one first");
});

it("moves one wish and never pins the choice of a language", () => {
  expect(moved(["a", "b", "c"], 2, -1)).toEqual(["a", "c", "b"]);
  expect(moved(["a", "b", "c"], 0, 1)).toEqual(["b", "a", "c"]);
  const language = { ...wish("l", "Chose answers in Hindi."), evidence: [{ words: null }] };
  expect(canPin(language as Memory)).toBe(false);
  expect(canPin(wish("w", "Short answers."))).toBe(true);
});
