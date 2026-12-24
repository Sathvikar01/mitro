import { expect, it } from "vitest";

import { placeNotes } from "./margin";

const note = (key: string, want: number, height = 100) => ({ key, want, height });

it("leaves notes beside their passages when there is room", () => {
  expect([...placeNotes([note("a", 0), note("b", 400)], null)]).toEqual([
    ["a", 0],
    ["b", 400],
  ]);
});

it("keeps the active note in place and moves the others", () => {
  const tops = placeNotes([note("a", 200), note("b", 220), note("c", 240)], "b");
  expect(tops.get("b")).toBe(220);
  expect(tops.get("a")).toBe(96);
  expect(tops.get("c")).toBe(344);
});

it("never puts a note above the page or over another note", () => {
  const tops = placeNotes([note("a", 10), note("b", 20), note("c", 30)], "c");
  expect([...tops.values()]).toEqual([0, 124, 248]);
});
