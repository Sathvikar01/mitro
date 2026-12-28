import { expect, test } from "vitest";

import { linksOf, nameOf } from "./links";
import type { Memory, MemoryLink } from "./types";

const page = (id: string) => ({ id }) as Memory;
const link = (
  id: string,
  one: string,
  two: string,
  more: Partial<MemoryLink> = {},
): MemoryLink => ({
  id,
  relation: "same",
  name: null,
  created_at: "2026-12-28T10:00:00Z",
  one: page(one),
  two: page(two),
  ...more,
});

test("each page shows its links from its own side", () => {
  const pages = linksOf([link("1", "a", "b"), link("2", "b", "c")]);
  const seen = (id: string) => pages.get(id)?.map((one) => [one.link.id, one.other.id]);
  expect(seen("a")).toEqual([["1", "b"]]);
  expect(seen("b")).toEqual([
    ["1", "a"],
    ["2", "c"],
  ]);
  expect(seen("d")).toBeUndefined();
});

test("the name of a link is the reader's own, or the name of its kind", () => {
  expect(nameOf(link("1", "a", "b"))).toBe("Same idea");
  expect(nameOf(link("1", "a", "b", { relation: "different" }))).toBe("Different view");
  expect(nameOf(link("1", "a", "b", { relation: "own", name: "Coming home" }))).toBe("Coming home");
});
