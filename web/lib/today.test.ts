import { describe, expect, it, vi } from "vitest";

import type { BriefingPart } from "./types";
import {
  bestParts,
  clock,
  dayText,
  inMarks,
  isTelegramLink,
  lastDays,
  placeIn,
  planText,
  sameZone,
  todayPath,
  visitEnds,
  zoneList,
  zoneName,
} from "./today";

// The words come with the account of the reader, which these functions never ask for.
vi.mock("./supabase", () => ({ supabase: {} }));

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
  it("names the days in the language of the reader", () => {
    const friday = new Date(2026, 11, 25);
    expect(lastDays(1, friday, "hi")).toEqual(["शुक्रवार"]);
    expect(lastDays(2, friday, "en", "narrow")).toEqual(["T", "F"]);
  });
});

it("names where a plan ends", () => {
  expect(planText(plan)).toBe("10 minutes, to the end of A Caucus-Race");
  expect(planText({ ...plan, ends_chapter: false })).toBe("10 minutes, to a stop in A Caucus-Race");
  // The page already shows the title of the open chapter.
  expect(planText({ ...plan, minutes: 1 }, "en", "A Caucus-Race")).toBe(
    "1 minute, to the end of this chapter",
  );
  expect(planText(plan, "kn")).toMatch(/^10 ನಿಮಿಷ, .*: A Caucus-Race$/);
});

it("links to a place in a book", () => {
  expect([placeIn("b"), placeIn("b", 12)]).toEqual(["/read/b", "/read/b?at=12"]);
});

describe("bestParts", () => {
  const part = (kind: BriefingPart["kind"]) => ({ kind, text: kind }) as BriefingPart;
  const kinds = (...all: BriefingPart["kind"][]) => {
    const { best, rest } = bestParts(all.map(part));
    return [best, rest].map((parts) => parts.map(({ kind }) => kind));
  };

  it("leaves out the place, which the page says already", () => {
    expect(kinds("place", "memory", "plan")).toEqual([["memory", "plan"], []]);
    expect(kinds("place")).toEqual([["place"], []]);
  });
  it("shows the best two in their own order, and keeps the rest", () => {
    expect(kinds("place", "line", "memory", "progress", "plan")).toEqual([
      ["memory", "plan"],
      ["line", "progress"],
    ]);
  });
  it("does not hide one part alone", () => {
    expect(kinds("place", "scene", "memory", "progress")).toEqual([
      ["scene", "memory", "progress"],
      [],
    ]);
  });
});

describe("time zones", () => {
  it("names the place first, with its name of today", () => {
    expect(zoneName("Asia/Calcutta")).toBe("Kolkata (Asia)");
    expect(zoneName("America/Argentina/Buenos_Aires")).toBe("Buenos Aires, Argentina (America)");
    expect(zoneName("UTC")).toBe("UTC");
  });
  it("starts with the device and the zone in use, and has each place once", () => {
    const names = zoneList("Europe/Paris", "Asia/Kolkata").map(({ label }) => label);
    expect(names.slice(0, 2)).toEqual(["Paris (Europe)", "Kolkata (Asia)"]);
    expect(new Set(names).size).toBe(names.length);
    expect(names.slice(2)).toEqual([...names.slice(2)].sort((a, b) => a.localeCompare(b)));
  });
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
