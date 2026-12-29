import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { ProgressQueue, type SaveState, type Step } from "./progress-queue";

let sent: Step[];
let states: SaveState[];

beforeEach(() => {
  vi.useFakeTimers();
  sent = [];
  states = [];
});
afterEach(() => vi.useRealTimers());

const record = async (step: Step): Promise<void> => {
  sent.push(step);
};
const queue = (send = record) => new ProgressQueue(send, (state) => states.push(state));

it("merges ordinary reading into one request", async () => {
  const progress = queue();
  for (const id of ["p1", "p2", "p3"]) progress.add(id, "read");
  await vi.advanceTimersByTimeAsync(1000);
  expect(sent.map((s) => s.passage_id)).toEqual(["p3"]);
  expect(states).toEqual(["saving", "saved"]);
});

it("sends a jump before the reading that follows it", async () => {
  const progress = queue();
  progress.add("p1", "read");
  progress.add("p90", "jump");
  progress.add("p91", "read");
  await vi.advanceTimersByTimeAsync(1000);
  expect(sent.map((s) => [s.passage_id, s.movement])).toEqual([
    ["p1", "read"],
    ["p90", "jump"],
    ["p91", "read"],
  ]);
});

it("repeats a failed step with the same key", async () => {
  const keys: string[] = [];
  let online = false;
  const progress = queue(async (step) => {
    keys.push(step.idempotency_key);
    if (!online) throw new Error("offline");
  });
  progress.add("p1", "read");
  await vi.advanceTimersByTimeAsync(1000);
  expect(states.at(-1)).toBe("failed");
  online = true;
  await vi.advanceTimersByTimeAsync(5000);
  expect(states.at(-1)).toBe("saved");
  expect(new Set(keys).size).toBe(1);
});

it("does not lose a step that arrives while another one is on its way", async () => {
  let finish: () => void = () => {};
  const progress = queue((step) => {
    sent.push(step);
    return new Promise<void>((resolve) => (finish = resolve));
  });
  progress.add("p1", "read");
  await vi.advanceTimersByTimeAsync(800);
  progress.add("p2", "read");
  finish();
  await vi.advanceTimersByTimeAsync(800);
  expect(sent.map((s) => s.passage_id)).toEqual(["p1", "p2"]);
});

it("sends the waiting step when the page closes", () => {
  const progress = queue();
  progress.add("p5", "read");
  progress.close();
  expect(sent.map((s) => s.passage_id)).toEqual(["p5"]);
});

it("saves at once before a question, and waits for a save that goes on", async () => {
  let reply = () => {};
  const progress = queue(async (step) => {
    sent.push(step);
    await new Promise<void>((done) => (reply = done));
  });
  progress.add("p1", "read");
  let known = false;
  void progress.flush().then(() => (known = true));
  expect(sent.map((s) => s.passage_id)).toEqual(["p1"]); // It did not wait for the timer.
  await vi.advanceTimersByTimeAsync(10);
  expect(known).toBe(false);
  void progress.flush();
  reply();
  await vi.advanceTimersByTimeAsync(10);
  expect(known).toBe(true);
  expect(sent).toHaveLength(1);
});
