import { expect, it } from "vitest";

import { asSeen, newestUnseen, otherPlaces, unseenIds, without } from "./insights";
import type { Insight, Said, UsedMemory } from "./types";

const insight = (id: string, seen = false) => ({ id, seen }) as Insight;
const said = (memory_id: string) => ({ memory_id }) as Said;
const used = { memory_id: "m", kind: "semantic", text: "", note: "" } as UsedMemory;

it("tells about the newest one that the reader has not seen", () => {
  expect(newestUnseen([insight("c", true), insight("b"), insight("a")])?.id).toBe("b");
  expect(newestUnseen([insight("a", true)])).toBeUndefined();
  expect(newestUnseen(undefined)).toBeUndefined();
});

it("marks only the ones that were shown", () => {
  const list = [insight("c", true), insight("b"), insight("a")];
  expect(unseenIds(list)).toEqual(["b", "a"]);
  expect(unseenIds(asSeen(list, ["b"]))).toEqual(["a"]);
});

it("takes away the one that is not right", () => {
  expect(without([insight("b"), insight("a")], "b").map(({ id }) => id)).toEqual(["a"]);
});

it("shows only the other places of an idea", () => {
  const thread = { id: "t", reason: "", pages: [said("a"), said("m"), said("b")] };
  const ids = (memory: UsedMemory) => otherPlaces(memory).map((page) => page.memory_id);
  expect(ids({ ...used, thread })).toEqual(["a", "b"]);
  expect(ids({ ...used, thread, earlier: said("a") })).toEqual(["b"]);
});

it("reads an older answer, which has no thread", () => {
  expect(otherPlaces(used)).toEqual([]);
  expect(otherPlaces({ ...used, thread: null, earlier: null })).toEqual([]);
});
