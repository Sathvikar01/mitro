import { ApiError, get, send } from "./api";
import type { Step } from "./progress-queue";
import { readerId } from "./supabase";

type Unsaved = { session_id: string; steps: Step[]; at: number };

// A place older than this can be behind the place that another device saved since.
const DAY = 24 * 60 * 60 * 1000;
const prefix = (reader: string) => `serene.unsaved.${reader}.`;

/** Keeps the steps that the server has not confirmed, for a page that closes or goes offline. */
export function keepUnsaved(bookId: string, session_id: string, steps: Step[]) {
  const reader = readerId();
  if (!reader) return;
  const key = prefix(reader) + bookId;
  try {
    if (steps.length === 0) localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify({ session_id, steps, at: Date.now() }));
  } catch {
    // Storage is full or blocked. The place is still saved while the page is open.
  }
}

/** Sends what an earlier page could not. The server ignores a step that it already has. */
async function sendUnsaved() {
  const reader = readerId();
  if (!reader) return;
  const keys = Object.keys(localStorage).filter((key) => key.startsWith(prefix(reader)));
  for (const key of keys) {
    const text = localStorage.getItem(key)!;
    const { session_id, steps, at }: Unsaved = JSON.parse(text);
    const path = `/books/${key.slice(prefix(reader).length)}/progress`;
    try {
      for (const step of Date.now() - at < DAY ? steps : [])
        await send("PUT", path, { body: { ...step, session_id } });
    } catch (error) {
      if (!(error instanceof ApiError) || error.status === 0 || error.status >= 500) return;
      // The server refused the step, for example because the book is gone.
    }
    if (localStorage.getItem(key) === text) localStorage.removeItem(key);
  }
}

/** Loads books with their place. The last steps go first, or the place would be old. */
export async function getWithPlace<T>(path: string): Promise<T> {
  await sendUnsaved();
  return get<T>(path);
}
