import { expect, it } from "vitest";

import { choices } from "./choices";

const works = async () => undefined;
const fails = async () => {
  throw new Error("offline");
};

it("keeps what is saved after a failure, and a second try can save it", async () => {
  const choose = choices<string>();
  expect(await choose("en", "kn", fails)).toMatchObject({ saved: "en", last: true });
  expect(await choose("en", "kn", works)).toEqual({ saved: "kn", last: true });
});

it("never goes back to a choice that was only on the screen", async () => {
  const choose = choices<string>();
  const first = choose("en", "kn", fails);
  const second = choose("kn", "hi", fails); // The screen showed "kn", but it was not saved.
  expect(await first).toMatchObject({ saved: "en", last: false });
  expect(await second).toMatchObject({ saved: "en", last: true });
});

it("goes back to the first of two fast choices when only the second one fails", async () => {
  const choose = choices<string>();
  const first = choose("en", "kn", works);
  const second = choose("kn", "hi", fails);
  expect(await first).toEqual({ saved: "kn", last: false });
  expect(await second).toMatchObject({ saved: "kn", last: true });
});

it("sends the choices in their order", async () => {
  const choose = choices<string>();
  const sent: string[] = [];
  const slow = async (value: string) => {
    await new Promise((done) => setTimeout(done, value === "kn" ? 20 : 0));
    sent.push(value);
  };
  await Promise.all([choose("en", "kn", slow), choose("kn", "hi", slow)]);
  expect(sent).toEqual(["kn", "hi"]);
});
