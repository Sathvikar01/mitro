"use client";

import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";

import { cn } from "@/lib/utils";

/** A tab or a filter that changes what stands under it: a line under the one in use. */
export const TAB =
  "text-soft hover:text-ink aria-[current=page]:border-teal aria-[current=page]:text-teal aria-pressed:border-teal aria-pressed:text-teal flex h-11 min-w-6 shrink-0 items-center justify-center gap-2 border-b-2 border-transparent font-medium whitespace-nowrap transition-colors focus-visible:-outline-offset-2";

/**
 * One row that never wraps. On a narrow screen it scrolls sideways, and the names fade at the edge
 * that has more of them.
 */
export function TabRow({ className, children }: { className?: string; children: ReactNode }) {
  const row = useRef<HTMLDivElement>(null);
  const [more, setMore] = useState({ left: false, right: false });

  const look = useCallback(() => {
    const box = row.current;
    if (!box) return;
    const left = box.scrollLeft > 4;
    const right = box.scrollLeft + box.clientWidth < box.scrollWidth - 4;
    setMore((now) => (now.left === left && now.right === right ? now : { left, right }));
  }, []);

  useEffect(() => {
    const box = row.current!;
    // The one in use can stand outside the screen at first.
    const used = box.querySelector<HTMLElement>("[aria-current=page], [aria-pressed=true]");
    if (used && used.offsetLeft + used.offsetWidth > box.clientWidth)
      box.scrollLeft = used.offsetLeft - 48;
    const watch = new ResizeObserver(look);
    watch.observe(box);
    for (const name of box.children) watch.observe(name); // Another language has other widths.
    return () => watch.disconnect();
  }, [look]);

  const from = more.left ? "transparent, #000 3rem" : "#000, #000";
  const to = more.right ? "#000 calc(100% - 3.5rem), transparent" : "#000, #000";
  return (
    <div className={cn("shadow-[inset_0_-1px_0_var(--rule)]", className)}>
      <div
        ref={row}
        onScroll={look}
        style={
          more.left || more.right
            ? { maskImage: `linear-gradient(to right, ${from}, ${to})` }
            : undefined
        }
        className="relative flex [scrollbar-width:none] gap-6 overflow-x-auto overscroll-x-contain [&::-webkit-scrollbar]:hidden"
      >
        {children}
      </div>
    </div>
  );
}

/** Filters of a list: one of them is always in use. */
export function FilterRow<K extends string>({
  label,
  value,
  options,
  onChange,
  className,
}: {
  label: string;
  value: K;
  options: readonly (readonly [key: K, name: ReactNode])[];
  onChange: (value: K) => void;
  className?: string;
}) {
  return (
    <div role="group" aria-label={label} className={className}>
      <TabRow>
        {options.map(([key, name]) => (
          <button
            key={key}
            type="button"
            aria-pressed={key === value}
            className={TAB}
            onClick={() => onChange(key)}
          >
            {name}
          </button>
        ))}
      </TabRow>
    </div>
  );
}
