import { freshToken, lastToken } from "./supabase";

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
        ...(options.body !== undefined && { "content-type": "application/json" }),
      },
      body: options.form ?? (options.body !== undefined ? JSON.stringify(options.body) : undefined),
    });
  } catch {
    throw new ApiError(0, "offline", "Serene Reads cannot be reached. Check your connection.");
  }
  if (response.ok) return response;
  const problem = await response.json().catch(() => null);
  throw new ApiError(
    response.status,
    problem?.error?.code ?? "unknown",
    problem?.error?.message ?? "Something did not work. Try again.",
  );
}

export async function send<T>(method: string, path: string, options?: Options): Promise<T> {
  const response = await call(method, path, options);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export const get = <T>(path: string) => send<T>("GET", path);

export const openAudio = (path: string) => call("POST", path);

export async function getAudio(path: string): Promise<Blob> {
  return (await call("POST", path)).blob();
}

export const messageOf = (error: unknown) =>
  error instanceof Error ? error.message : "Something did not work. Try again.";
