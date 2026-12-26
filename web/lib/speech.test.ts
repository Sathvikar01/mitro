// @vitest-environment jsdom
import { beforeEach, expect, it, vi } from "vitest";

import { openAudio } from "./api";
import { speechOf } from "./speech";

vi.mock("./api", () => ({ openAudio: vi.fn(async () => new Response("sound")) }));

beforeEach(() => {
  vi.mocked(openAudio).mockClear();
  let made = 0;
  URL.createObjectURL = () => `blob:${++made}`;
  URL.revokeObjectURL = vi.fn();
});

it("makes the speech of the same words once", async () => {
  const first = await speechOf("/explanations/1/audio", "She ran.");
  expect(await speechOf("/explanations/1/audio", "She ran.")).toBe(first);
  expect(openAudio).toHaveBeenCalledTimes(1);
});

it("makes it again after a memory of the answer is deleted", async () => {
  await speechOf("/explanations/2/audio", "She ran.\nYou laughed at it.");
  await speechOf("/explanations/2/audio", "She ran.");
  expect(openAudio).toHaveBeenCalledTimes(2);
});

it("keeps only the last few", async () => {
  for (let i = 0; i < 12; i++) await speechOf(`/explanations/many-${i}/audio`, "She ran.");
  expect(URL.revokeObjectURL).toHaveBeenCalled();
  await speechOf("/explanations/many-0/audio", "She ran.");
  expect(openAudio).toHaveBeenCalledTimes(13);
});
