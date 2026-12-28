import { freshToken, lastToken } from "./supabase";
import { apostrophes } from "./text";

const BASE = "/api/v1";
const LONGEST_WAIT = 90_000; // Without a limit, a lost upload shows "Writing it down…" for ever.

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

// The open book is read without memory. Each request says it, because the session on the server can
// fail to start, and the words of the reader must stay out of the memory then too.
let withoutMemory = false;
export const readWithoutMemory = (on: boolean) => {
  withoutMemory = on;
};

type Options = { body?: unknown; form?: FormData; keepalive?: boolean };

async function call(method: string, path: string, options: Options = {}): Promise<Response> {
  const token = options.keepalive ? lastToken() : await freshToken();
  let response: Response;
  try {
    response = await fetch(BASE + path, {
      method,
      keepalive: options.keepalive,
      signal: AbortSignal.timeout(LONGEST_WAIT),
      headers: {
        ...(token && { authorization: `Bearer ${token}` }),
        ...(withoutMemory && { "x-mitro-memory": "off" }),
        ...(options.body !== undefined && { "content-type": "application/json" }),
      },
      body: options.form ?? (options.body !== undefined ? JSON.stringify(options.body) : undefined),
    });
  } catch {
    throw new ApiError(0, "offline", "Mitro cannot be reached. Check your connection.");
  }
  if (response.ok) return response;
  const problem = await response.json().catch(() => null);
  throw new ApiError(
    response.status,
    problem?.error?.code ?? "unknown",
    problem?.error?.message ??
      (response.status >= 500
        ? "The server did not answer. Wait a minute, then try again."
        : "Mitro could not do this. Load the page again, then try one more time."),
  );
}

const printed = (key: string, value: unknown) =>
  typeof value === "string" && /^(?:book_|chapter_)?title$/.test(key) ? apostrophes(value) : value;

export async function send<T>(method: string, path: string, options?: Options): Promise<T> {
  const response = await call(method, path, options);
  return (response.status === 204 ? undefined : JSON.parse(await response.text(), printed)) as T;
}

export const get = <T>(path: string) => send<T>("GET", path);

export async function getAudio(path: string): Promise<Blob> {
  return (await call("POST", path)).blob();
}

/** A file that the server makes from the choices of the reader. */
export async function getFile(path: string, body: unknown): Promise<Blob> {
  return (await call("POST", path, { body })).blob();
}

export const messageOf = (error: unknown) =>
  error instanceof Error
    ? error.message
    : "Mitro could not do this. Load the page again, then try one more time.";
