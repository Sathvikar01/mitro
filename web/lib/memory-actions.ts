import { send } from "./api";
import type { Memory } from "./types";

/** What the reader can do with a memory, from the Journal and from an answer that used it. */
export const correctMemory = async (id: string, text: string, key: string) =>
  (
    await send<{ id: string }>("POST", `/memories/${id}/correction`, {
      body: { text, idempotency_key: key },
    })
  ).id; // The id of the version that takes its place.

export const stopMemory = (id: string) => send("POST", `/memories/${id}/retraction`);

export const restoreMemory = (id: string) => send("POST", `/memories/${id}/restoration`);

/** In use: a version that Mitro put in its place a moment ago has to go too. */
export const deleteMemory = ({ id, status }: Memory) =>
  send("DELETE", `/memories/${id}${status === "active" ? "?in_use=true" : ""}`);
