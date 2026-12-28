import { expect, it } from "vitest";

import { bookNames } from "./books";
import type { Edition } from "./types";

const book = (id: string, more: Partial<Edition> = {}): Edition => ({
  id,
  title: "Alice",
  author: "Lewis Carroll",
  edition_label: null,
  created_at: "2026-12-24T05:00:00Z",
  ...more,
});
const names = (...books: Edition[]) => [...bookNames(books).values()];

it("uses the title alone when it is the only one", () => {
  expect(names(book("a"), book("b", { title: "Emma" }))).toEqual(["Alice", "Emma"]);
});

it("adds the first thing that differs: the author, the edition or the day", () => {
  expect(names(book("a"), book("b", { author: "Retold" }))).toEqual([
    "Alice, Lewis Carroll",
    "Alice, Retold",
  ]);
  expect(names(book("a"), book("b", { edition_label: "Second edition" }))).toEqual([
    "Alice",
    "Alice, Second edition",
  ]);
  expect(names(book("a"), book("b", { created_at: "2026-12-26T05:00:00Z" }))).toEqual([
    "Alice, added 24 December 2026",
    "Alice, added 26 December 2026",
  ]);
});

it("never gives two books one name", () => {
  const same = names(book("a"), book("b"), book("c", { author: "Retold" }));
  expect(new Set(same).size).toBe(3);
  expect(same).toContain("Alice, Retold");
});
