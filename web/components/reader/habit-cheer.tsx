"use client";

import { useEffect, useRef } from "react";
import { toast } from "sonner";
import useSWR from "swr";

import { cheersDue } from "@/lib/habits";
import type { Habits } from "@/lib/types";
import { fill, useWords } from "@/lib/words";
import { HABITS } from "@/lib/words/pages";

const TICK = 5_000; // Milliseconds between two looks at the clock.

/** A short cheer in the reader: the streak grew today, or today's goal is met. */
export function HabitCheer() {
  const { data, mutate } = useSWR<Habits>("/companion/habits", {
    shouldRetryOnError: false,
    revalidateOnFocus: false,
  });
  const { t } = useWords(HABITS);
  const first = useRef<Habits | null>(null);
  const said = useRef({ streak: false, goal: false });
  const seen = useRef(0);
  const words = useRef(t);
  const ready = Boolean(data);

  useEffect(() => {
    words.current = t;
  }, [t]);
  useEffect(() => {
    // Only the first answer counts: later ones already hold today's reading.
    if (data && !first.current) first.current = data;
  }, [data]);

  useEffect(() => {
    if (!ready) return;
    const id = setInterval(() => {
      const start = first.current;
      if (!start || document.visibilityState !== "visible") return;
      seen.current += TICK / 1000;
      const due = cheersDue(start, seen.current, said.current);
      if (due.streak) {
        said.current.streak = true;
        toast.success(
          due.streak === 1
            ? words.current.cheerFirst
            : fill(words.current.cheerStreak, { count: due.streak }),
        );
      }
      if (due.goal) {
        said.current.goal = true;
        toast.success(fill(words.current.cheerGoal, { goal: due.goal }));
      }
      if (due.streak || due.goal) void mutate();
    }, TICK);
    return () => clearInterval(id);
  }, [ready, mutate]);

  return null;
}
