"use client";

import { type RefObject, useEffect, useRef, useState } from "react";

import { send } from "./api";
import { readingOf } from "./memory";

const LOOK_AGAIN = 5_000;
const MOST_LOOKS = 40; // Longer than a run can take, then the reader decides.

/**
 * Lets Mitro read the latest words when the journal opens, and says how it went. `refresh` brings
 * the new pages. While another run reads the words, this asks again. That costs nothing.
 */
export function useLatestReading(refresh: RefObject<() => Promise<void>>) {
  const [outcome, setOutcome] = useState("looking");
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const open = useRef(false);

  const look = useRef(async (looks = 0): Promise<void> => {
    clearTimeout(timer.current);
    let found = "failed";
    try {
      found = (await send<{ outcome: string }>("POST", "/memories/consolidation")).outcome;
    } catch {
      // The reader sees that it failed, and can try again.
    }
    // After "busy", "idle" means that the other run has written its pages.
    if (found !== "idle" || looks > 0) await refresh.current();
    if (!open.current) return;
    if (readingOf(found).next !== "look again") return setOutcome(found);
    setOutcome(looks < MOST_LOOKS ? found : "failed");
    if (looks < MOST_LOOKS)
      timer.current = setTimeout(() => void look.current(looks + 1), LOOK_AGAIN);
  });

  useEffect(() => {
    open.current = true;
    // The delay lets React's development double mount cancel the first request.
    timer.current = setTimeout(() => void look.current(), 0);
    return () => {
      open.current = false;
      clearTimeout(timer.current);
    };
  }, []);

  return {
    outcome,
    look: async () => {
      if (outcome === "limited") return; // A second request cannot help now.
      setOutcome("looking");
      await look.current();
    },
  };
}
