import { beforeEach, expect, it, vi } from "vitest";

import { ApiError } from "./api";
import { getWithPlace, keepUnsaved } from "./unsaved";

const calls = vi.hoisted(() => [] as string[]);
const server = vi.hoisted(() => ({ reader: "r1", refuse: null as Error | null }));

vi.mock("./supabase", () => ({ readerId: () => server.reader }));
vi.mock("./api", () => {
  class ApiError extends Error {
    constructor(readonly status: number) {
      super();
    }
  }
  const send = async (method: string, path: string, { body }: { body: { passage_id: string } }) => {
    if (server.refuse) throw server.refuse;
    calls.push(`${method} ${path} ${body.passage_id}`);
  };
  return { ApiError, send, get: async (path: string) => calls.push(`GET ${path}`) };
});

const step = (passage_id: string) => ({
  passage_id,
  movement: "read" as const,
  idempotency_key: `key-${passage_id}`,
});
const refusal = (status: number) => new (ApiError as unknown as new (s: number) => Error)(status);

beforeEach(() => {
  calls.length = 0;
  server.reader = "r1";
  server.refuse = null;
  // Entries are plain properties of the object, as Object.keys needs in a browser.
  const storage: Record<string, string> = Object.create({
    getItem(this: Record<string, string>, key: string) {
      return this[key] ?? null;
    },
    setItem(this: Record<string, string>, key: string, value: string) {
      this[key] = value;
    },
    removeItem(this: Record<string, string>, key: string) {
      delete this[key];
    },
  });
  vi.stubGlobal("localStorage", storage);
});

it("sends the steps of a closed page, in order, before it loads the books", async () => {
  keepUnsaved("b1", "s1", [step("p1"), step("p2")]);
  await getWithPlace("/books");
  await getWithPlace("/books");
  const put = "PUT /books/b1/progress";
  expect(calls).toEqual([`${put} p1`, `${put} p2`, "GET /books", "GET /books"]);
});

it("keeps the steps while the server cannot be reached, and drops refused ones", async () => {
  keepUnsaved("b1", "s1", [step("p1")]);
  server.refuse = refusal(0);
  await getWithPlace("/books");
  expect(Object.keys(localStorage)).toHaveLength(1);
  server.refuse = refusal(404);
  await getWithPlace("/books");
  expect(Object.keys(localStorage)).toHaveLength(0);
});

it("keeps the steps while the sign-in is refreshed", async () => {
  keepUnsaved("b1", "s1", [step("p1")]);
  server.refuse = refusal(401);
  await getWithPlace("/books");
  expect(Object.keys(localStorage)).toHaveLength(1);
});

it("loads the books when the browser blocks the storage", async () => {
  const blocked = () => {
    throw new Error("SecurityError");
  };
  vi.stubGlobal("localStorage", new Proxy({}, { get: blocked, ownKeys: blocked }));
  await getWithPlace("/books");
  expect(calls).toEqual(["GET /books"]);
});

it("never sends the steps of another reader, or a place from another day", async () => {
  keepUnsaved("b1", "s1", [step("p1")]);
  server.reader = "r2";
  await getWithPlace("/books");
  server.reader = "r1";
  vi.useFakeTimers({ now: Date.now() + 25 * 60 * 60 * 1000 });
  await getWithPlace("/books");
  vi.useRealTimers();
  expect(calls).toEqual(["GET /books", "GET /books"]);
});
