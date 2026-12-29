"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, readWithoutMemory, send } from "./api";
import { ProgressQueue, type SaveState, type Step } from "./progress-queue";
import type { Book, Movement } from "./types";
import { isRefused, keepUnsaved } from "./unsaved";

export type Place = Pick<Book, "current_seq" | "furthest_seq" | "completed_at">;

const isNotStarted = (error: unknown) => error instanceof ApiError && error.code === "not_started";

/**
 * One reading session for as long as the book is open, and the place inside it. Another choice about
 * the memory ends the session and starts a new one.
 */
export function useReading(book: Book, withoutMemory: boolean) {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [saving, setSaving] = useState<SaveState>("saved");
  const [place, setPlace] = useState<Place>(book);
  const queue = useRef<ProgressQueue | null>(null);
  const bookId = book.id;

  useEffect(() => {
    readWithoutMemory(withoutMemory);
    return () => readWithoutMemory(false);
  }, [withoutMemory]);

  useEffect(() => {
    let id = ""; // Of the open session. Empty after the page closed.
    let session = "";
    let started: Promise<unknown> = Promise.resolve();

    const begin = () => {
      const mine = (id = session = crypto.randomUUID());
      const body = { session_id: mine, without_memory: withoutMemory };
      started = send("POST", `/books/${bookId}/sessions`, { body }).then(
        () => {
          setSessionId(mine);
          // The last session can have ended without a memory check. This does it, or does nothing.
          void send("POST", "/memories/consolidation").catch(() => undefined);
        },
        () => undefined, // Reading works without a session. The next saved place tries again.
      );
    };
    const open = () => {
      begin();
      const save = async (step: Step, closing: boolean) => {
        if (!closing) await started;
        const put = () =>
          send<Place>("PUT", `/books/${bookId}/progress`, {
            body: { ...step, session_id: session },
            keepalive: closing,
          });
        try {
          const next = await put().catch(async (error) => {
            // The server does not know this book as open: the session did not start, or the reader
            // deleted the history in another window. Open it again, and then save the place.
            if (closing || !id || !isNotStarted(error)) throw error;
            begin();
            await started;
            return put();
          });
          if (!closing) setPlace(next);
        } catch (error) {
          if (isRefused(error) && !isNotStarted(error)) return;
          throw error;
        }
      };
      queue.current = new ProgressQueue(save, setSaving, (steps) =>
        keepUnsaved(bookId, session, steps),
      );
    };
    const close = () => {
      if (!id) return;
      queue.current?.close();
      void send("POST", `/sessions/${id}/end`, { keepalive: true }).catch(() => undefined);
      id = "";
    };
    const reopen = (event: PageTransitionEvent) => event.persisted && open();
    const online = () => queue.current?.retry();

    // The delay lets React's development double mount skip the first, unused session.
    const opening = setTimeout(open, 0);
    window.addEventListener("pagehide", close);
    window.addEventListener("pageshow", reopen);
    window.addEventListener("online", online);
    return () => {
      clearTimeout(opening);
      close();
      window.removeEventListener("pagehide", close);
      window.removeEventListener("pageshow", reopen);
      window.removeEventListener("online", online);
    };
  }, [bookId, withoutMemory]);

  const moveTo = useCallback((passageId: string, movement: Movement) => {
    queue.current?.add(passageId, movement);
  }, []);

  /** The server knows the place now. A question about the page needs that. */
  const settle = useCallback(async () => queue.current?.flush(), []);

  return { sessionId, saving, place, moveTo, settle };
}
