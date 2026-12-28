import { describe, expect, it } from "vitest";

import {
  clock,
  dayText,
  inMarks,
  isTelegramLink,
  lastDays,
  placeIn,
  planText,
  timezones,
  weekText,
  sameZone,
  todayPath,
  visitEnds,
} from "./today";

const plan = {
  book_id: "b",
  minutes: 10,
  from_seq: 4,
  to_seq: 9,
  words: 1900,
  ends_chapter: true,
  chapter_title: "A Caucus-Race",
};

describe("dayText", () => {
  it("names the day of the server, whatever the zone of the browser is", () => {
    expect(dayText("2027-01-03")).toMatch(/^Sunday,? 3 January$/);
  });
});

describe("clock", () => {
  it("shows minutes and two digits of seconds", () => {
    expect([clock(0), clock(9.9), clock(75.4)]).toEqual(["0:00", "0:09", "1:15"]);
  });
  it("accepts a length that is not known yet", () => {
    expect([clock(null), clock(NaN), clock(Infinity)]).toEqual(["0:00", "0:00", "0:00"]);
  });
});

describe("week", () => {
  it("ends with today", () => {
    const days = lastDays(7, new Date(2026, 11, 25)); // A Friday.
    expect(days).toHaveLength(7);
    expect([days[0], days[6]]).toEqual(["Saturday", "Friday"]);
  });
  it("says what happened and nothing more", () => {
    const week = (read: number, minutes: number) =>
      weekText({ days: Array.from({ length: 7 }, (_, i) => i < read), minutes });
    expect(week(0, 0)).toBe("No reading in the last 7 days.");
    expect(week(4, 38)).toBe("You read on 4 of the last 7 days, 38 minutes in all.");
    expect(week(1, 1)).toBe("You read on 1 of the last 7 days, 1 minute in all.");
    expect(week(1, 0)).toBe("You read on 1 of the last 7 days.");
  });
});

it("names where a plan ends", () => {
  expect(planText(plan)).toBe("10 minutes, to the end of A Caucus-Race");
  expect(planText({ ...plan, ends_chapter: false })).toBe("10 minutes, to a stop in A Caucus-Race");
});

it("links to a place in a book", () => {
  expect([placeIn("b"), placeIn("b", 12)]).toEqual(["/read/b", "/read/b?at=12"]);
});

it("keeps the zone in use in the list", () => {
  const zones = timezones(["Asia/Kolkata", "Asia/Kolkata"]);
  expect(zones.filter((zone) => zone === "Asia/Kolkata")).toHaveLength(1);
  expect(zones).toEqual([...zones].sort());
});

it("follows only links to Telegram", () => {
  expect(isTelegramLink("https://t.me/mitro_bot?start=abc")).toBe(true);
  expect(isTelegramLink("https://t.me.example.com/x")).toBe(false);
  expect(isTelegramLink("javascript:alert(1)")).toBe(false);
});

it("two names of one zone are the same zone", () => {
  expect(sameZone("Asia/Calcutta", "Asia/Kolkata")).toBe(true);
  expect(sameZone("Asia/Kolkata", "Europe/Paris")).toBe(false);
  expect(sameZone("Not/AZone", "Asia/Kolkata")).toBe(false);
});

describe("a visit to a quotation", () => {
  it("keeps the saved place until the reader is there again", () => {
    expect(visitEnds(4, 40, 5)).toBe(false);
    expect(visitEnds(4, 40, 39)).toBe(false);
    expect(visitEnds(4, 40, 40)).toBe(true);
    expect(visitEnds(60, 40, 61)).toBe(false);
    expect(visitEnds(60, 40, 40)).toBe(true);
    expect(visitEnds(40, 40, 41)).toBe(true);
  });
});

describe("todayPath", () => {
  it("names a book only when the reader chose one", () => {
    expect(todayPath()).toBe("/companion/today");
    expect(todayPath("b")).toBe("/companion/today?book_id=b");
  });
});

describe("inMarks", () => {
  it("adds marks only when the book has none", () => {
    expect(inMarks("Alice ran")).toBe("“Alice ran”");
    expect(inMarks("“Oh!” said Alice")).toBe("“Oh!” said Alice");
  });

  it("gives back a mark that the server cut off with the edge of the quotation", () => {
    expect(inMarks("What a feeling!” said Alice")).toBe("“What a feeling!” said Alice");
    expect(inMarks("Oh!” she said. “I must go")).toBe("“Oh!” she said. “I must go”");
    expect(inMarks("Alice said: “I must go")).toBe("“Alice said: “I must go””");
  });
});
