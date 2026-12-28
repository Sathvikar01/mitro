import { expect, it } from "vitest";

import { languageOf } from "./languages";
import { inUse, notInUse, stillWaits } from "./memory";
import type { Evidence, Memory } from "./types";

const memory = (id: string, more: Partial<Memory>) =>
  ({
    id,
    kind: "semantic",
    status: "active",
    supersedes_id: null,
    evidence: [],
    ...more,
  }) as Memory;
const did = (type: Evidence["type"], event_id = type as string) =>
  [{ type, event_id }] as Evidence[];

const all = [
  memory("now", { supersedes_id: "wrong", evidence: did("MEMORY_CORRECTED") }),
  memory("wrong", { status: "superseded" }),
  memory("later", { supersedes_id: "before", evidence: did("REFLECTION_RECORDED") }),
  memory("before", { status: "superseded" }),
  memory("gone", { status: "retracted" }),
  memory("wish", { kind: "preference" }),
];

it("shows only active memories of one kind as in use", () => {
  expect(inUse(all, "semantic").map((m) => m.id)).toEqual(["now", "later"]);
  expect(inUse(all, "preference").map((m) => m.id)).toEqual(["wish"]);
});

it("says why a memory is not in use", () => {
  expect(notInUse(all).map(({ memory, reason }) => [memory.id, reason])).toEqual([
    ["wrong", "You corrected this"],
    ["before", "You said something newer"],
    ["gone", "You took this back"],
  ]);
});

it("does not call a newer statement a correction, when it replaced one", () => {
  const correction = did("MEMORY_CORRECTED", "k");
  const versions = [
    memory("c", {
      supersedes_id: "b",
      evidence: [...correction, ...did("REFLECTION_RECORDED")],
    }),
    memory("b", { status: "superseded", supersedes_id: "a", evidence: correction }),
    memory("a", { status: "superseded", evidence: did("QUESTION_ASKED") }),
  ];
  expect(notInUse(versions).map(({ memory, reason }) => [memory.id, reason])).toEqual([
    ["b", "You said something newer"],
    ["a", "You corrected this"],
  ]);
});

it("knows when the latest words still wait to be read", () => {
  expect(["failed", "waiting", "limited"].map(stillWaits)).toEqual([true, true, true]);
  expect(["done", "idle", "busy"].map(stillWaits)).toEqual([false, false, false]);
});

it("finds the language of the reader's words", () => {
  expect(["ಚಿಕ್ಕ ಉತ್ತರ", "छोटा उत्तर", "Short answers"].map(languageOf)).toEqual(["kn", "hi", "en"]);
});
