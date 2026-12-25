"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, send } from "./api";
import { ProgressQueue, type SaveState, type Step } from "./progress-queue";
import type { Book, Movement } from "./types";
import { keepUnsaved } from "./unsaved";

export type Place = Pick<Book, "current_seq" | "furthest_seq" | "completed_at">;

/** One reading session for as long as the book is open, and the place inside it. */
export function useReading(book: Book) {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [saving, setSaving] = useState<SaveState>("saved");
  const [place, setPlace] = useState<Place>(book);
  const queue = useRef<ProgressQueue | null>(null);
  const bookId = book.id;

  useEffect(() => {
    let id = "";
    let started: Promise<unknown> = Promise.resolve();

    const open = () => {
      const session = (id = crypto.randomUUID());
      started = send("POST", `/books/${bookId}/sessions`, { body: { session_id: session } }).then(
        () => {
          setSessionId(session);
          // The last session can have ended without a memory check. This does it, or does nothing.
          void send("POST", "/memories/consolidation").catch(() => undefined);
        },
        () => undefined, // Reading works without a session. The place is still saved.
      );
      const save = async (step: Step, closing: boolean) => {
        if (!closing) await started;
        try {
          const next = await send<Place>("PUT", `/books/${bookId}/progress`, {
            body: { ...step, session_id: session },
            keepalive: closing,
          });
          if (!closing) setPlace(next);
        } catch (error) {
          // The server refused this step. A retry gives the same result, so drop it.
          if (error instanceof ApiError && error.status >= 400 && error.status < 500) return;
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
  }, [bookId]);

  const moveTo = useCallback((passageId: string, movement: Movement) => {
    queue.current?.add(passageId, movement);
  }, []);

  return { sessionId, saving, place, moveTo };
}
