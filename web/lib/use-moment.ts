"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";

import { messageOf, send } from "./api";
import { type Spot, Trail } from "./moments";
import type { Moment } from "./types";

const REST = 1500; // The reader stays at a passage for this long.

/**
 * Looks in the background whether an earlier thought of the reader belongs to the page that they
 * reached. A failure is silent, and nothing on the page waits for it.
 */
export function useMoment({
  bookId,
  start,
  sessionId,
  furthest,
  on,
}: {
  bookId: string;
  start: Spot;
  sessionId: string | null;
  /** As the server knows it. It refuses a place that is not saved yet. */
  furthest: number | null;
  /** Not in a session without memory, and not when the reader wants only the book. */
  on: boolean;
}) {
  const [trail] = useState(() => new Trail(start));
  const [due, setDue] = useState<number | null>(null);
  const [moment, setMoment] = useState<Moment | null>(null);
  const rest = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(rest.current), []);

  const reach = useCallback(
    (spot: Spot, movement: "read" | "jump") => {
      clearTimeout(rest.current);
      if (movement === "jump") {
        trail.jump(spot);
        setDue(null);
      } else {
        rest.current = setTimeout(() => trail.read(spot) && setDue(spot.seq), REST);
      }
    },
    [trail],
  );

  const ready = on && sessionId !== null && due !== null && due <= (furthest ?? 0);
  useSWR(
    ready ? [`/books/${bookId}/moments`, due] : null,
    ([path, seq]) =>
      send<{ moment: Moment | null }>("POST", path as string, {
        body: { seq, session_id: sessionId },
      }),
    {
      revalidateIfStale: false,
      revalidateOnFocus: false,
      revalidateOnReconnect: false,
      shouldRetryOnError: false,
      onSuccess: ({ moment: found }) => found && setMoment(found),
    },
  );

  async function dismiss(shown: Moment) {
    setMoment(null);
    try {
      await send("POST", `/moments/${shown.id}/dismissal`);
    } catch (problem) {
      setMoment((now) => now ?? shown);
      toast.error(messageOf(problem));
    }
  }
  return { moment: on ? moment : null, reach, dismiss };
}
