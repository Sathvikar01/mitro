import { send } from "./api";
import type { Memory, Relation, Scope } from "./types";

/** What the reader can do with a memory, from the Journal and from an answer that used it. */
export const correctMemory = async (id: string, text: string, key: string) =>
  (
    await send<{ id: string }>("POST", `/memories/${id}/correction`, {
      body: { text, idempotency_key: key },
    })
  ).id; // The id of the version that takes its place.

/** Save a wish about the answers. A wish for a session or a book needs that place. */
export const tellMitro = (
  words: string,
  scope: Scope,
  place: { bookId?: string; sessionId?: string | null } = {},
) =>
  send("POST", "/statements", {
    body: {
      statement: {
        event_type: "PREFERENCE_STATED",
        preference: "in_own_words",
        value: words,
        scope: scope === "all" ? null : scope,
      },
      book_id: scope === "all" ? null : place.bookId,
      session_id: scope === "session" ? place.sessionId : null,
      idempotency_key: crypto.randomUUID(),
    },
  });

/** Let a wish for one book count in every book. */
export const widenMemory = (id: string) => send("POST", `/memories/${id}/every-book`);

/** The whole order of the pinned wishes. `before` is the order that the reader saw. */
export const pinMemories = (ids: string[], before: string[]) =>
  send("PUT", "/memories/pins", { body: { memory_ids: ids, before } });

/** Link two pages. The same pair again only changes how they belong together. */
export const linkMemories = (one: string, two: string, relation: Relation, name: string | null) =>
  send("POST", "/memory-links", { body: { one, two, relation, name } });

/** Both pages stay. */
export const unlinkMemories = (id: string) => send("DELETE", `/memory-links/${id}`);

/** Do not show this pair as a hint again. */
export const hideHint = (one: string, two: string) =>
  send("PUT", "/memory-links/hidden", { body: { one, two } });

export const stopMemory = (id: string) => send("POST", `/memories/${id}/retraction`);

export const restoreMemory = (id: string) => send("POST", `/memories/${id}/restoration`);

/** In use: a version that Mitro put in its place a moment ago has to go too. */
export const deleteMemory = ({ id, status }: Memory) =>
  send("DELETE", `/memories/${id}${status === "active" ? "?in_use=true" : ""}`);
