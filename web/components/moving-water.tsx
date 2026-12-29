"use client";

import { useEffect } from "react";

import { useStored } from "@/lib/stored";

const KEY = "mitro:moving-water";

/** Puts the choice on the page. The water and the floating book look at it. */
export function StillWater() {
  const [moves] = useStored(KEY, 1);
  useEffect(() => {
    document.documentElement.toggleAttribute("data-still", moves === 0);
  }, [moves]);
  return null;
}

/** The water moves without end, so the reader can stop it. */
export function MovingWater({ label = "Moving water" }: { label?: string }) {
  const [moves, setMoves] = useStored(KEY, 1);
  return (
    <label className="flex min-h-11 w-fit cursor-pointer items-center gap-2.5">
      <input
        type="checkbox"
        className="accent-voice size-4.5"
        checked={moves !== 0}
        onChange={(event) => setMoves(event.target.checked ? 1 : 0)}
      />
      {label}
    </label>
  );
}
