import { describe, expect, it } from "vitest";

import { FRAMES, Trail } from "./moments";

const at = (seq: number, chapter = 1) => ({ seq, chapter });
/** The places at which the reader is asked for, on the way from one passage to another. */
const readOn = (trail: Trail, from: number, to: number, chapter = 1) =>
  Array.from({ length: to - from + 1 }, (_, i) => from + i).filter((seq) =>
    trail.read(at(seq, chapter)),
  );

describe("Trail", () => {
  it("asks after eight passages, and then after eight more", () => {
    expect(readOn(new Trail(at(10)), 11, 30)).toEqual([18, 26]);
  });
  it("asks at the start of a new chapter, also when the last question was near", () => {
    const trail = new Trail(at(10));
    readOn(trail, 11, 19);
    expect(trail.read(at(20, 2))).toBe(true);
    expect(readOn(trail, 21, 28, 2)).toEqual([28]);
  });
  it("does not ask when a book opens or when the reader goes back", () => {
    const trail = new Trail(at(30, 2));
    expect(trail.read(at(30, 2))).toBe(false);
    expect(trail.read(at(12, 1))).toBe(false);
  });
  it("does not ask for the same place twice", () => {
    const trail = new Trail(at(1));
    expect(readOn(trail, 2, 12)).toEqual([9]);
    trail.jump(at(1));
    expect(readOn(trail, 2, 16)).toEqual([]);
    expect(trail.read(at(17))).toBe(true);
  });
  it("does not ask twice for the start of a chapter", () => {
    const trail = new Trail(at(5));
    expect(trail.read(at(6, 2))).toBe(true);
    trail.jump(at(5));
    expect(trail.read(at(6, 2))).toBe(false);
  });
  it("does not ask after a jump, and counts from the new place", () => {
    const trail = new Trail(at(1));
    trail.jump(at(50, 3));
    expect(trail.read(at(51, 3))).toBe(false);
    expect(readOn(trail, 52, 58, 3)).toEqual([58]);
  });
  it("takes a very long scroll as a jump", () => {
    const trail = new Trail(at(1));
    expect(trail.read(at(60, 2))).toBe(false);
    expect(readOn(trail, 61, 68, 2)).toEqual([68]);
  });
});

it("has one fixed sentence for each relation", () => {
  expect(FRAMES).toEqual({
    answers: "You asked this before.",
    echoes: "You noticed this before.",
    against: "You saw this differently before.",
  });
});
