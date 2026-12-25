import { send } from "./api";
import type { Transcript } from "./types";
import type { Recording } from "./use-recorder";

/** Sends one recording. The reader sees the words and can correct them before they are used. */
export function transcribe(
  bookId: string,
  { audio, seconds }: Recording,
  sessionId: string | null = null,
): Promise<Transcript> {
  const form = new FormData();
  form.append("audio", audio, "question");
  form.append("seconds", seconds.toFixed(2));
  form.append("idempotency_key", crypto.randomUUID());
  if (sessionId) form.append("session_id", sessionId);
  return send<Transcript>("POST", `/books/${bookId}/transcriptions`, { form });
}
