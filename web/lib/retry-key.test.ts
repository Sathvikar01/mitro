import { expect, it } from "vitest";

import { RetryKey } from "./retry-key";

it("keeps the key for the same action, and gives a new one for each change", () => {
  const keys = new RetryKey();
  const asked = { question: "Who is Alice?", answer_language: "kn", preset: null };
  const first = keys.for(asked);
  expect(keys.for({ ...asked })).toBe(first);
  const other = keys.for({ ...asked, answer_language: "hi" });
  expect(other).not.toBe(first);
  expect(keys.for({ ...asked, answer_language: "hi", preset: "explain" })).not.toBe(other);
});

it("gives a new key after the action is saved", () => {
  const keys = new RetryKey();
  const first = keys.for("the same words");
  keys.done();
  expect(keys.for("the same words")).not.toBe(first);
});
