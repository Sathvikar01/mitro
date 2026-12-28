"use client";

import { type ReactNode, type RefObject, useLayoutEffect, useRef, useState } from "react";

import { liftFor, type MarginItem, placeNotes } from "@/lib/margin";

export type Note = { key: string; passageId: string; content: ReactNode };

const HEADER = 80; // The header of the reader, and some air.

/** Notes stand beside the passage they belong to, like notes in the margin of a paper book. */
export function Margin({
  notes,
  active,
  text,
}: {
  notes: Note[];
  active: string | null;
  text: RefObject<HTMLElement | null>;
}) {
  const margin = useRef<HTMLElement>(null);
  const [tops, setTops] = useState<Map<string, number>>(new Map());
  // An answer is longer than its question. Then the open note goes up, and it stays up.
  const lift = useRef<{ key: string | null; by: number }>({ key: null, by: 0 });

  useLayoutEffect(() => {
    const box = margin.current;
    const book = text.current;
    if (!box || !book) return;
    const place = () => {
      const zero = box.getBoundingClientRect().top;
      const items: MarginItem[] = [];
      for (const element of box.querySelectorAll<HTMLElement>("[data-note]")) {
        const passage = book.querySelector(`[data-passage="${element.dataset.anchor}"]`);
        if (!passage) continue;
        const { top, bottom } = passage.getBoundingClientRect();
        const key = element.dataset.note!;
        const height = element.offsetHeight;
        let want = top - zero;
        if (key === active) {
          if (lift.current.key !== key) lift.current = { key, by: 0 };
          const view = { top: HEADER, bottom: window.innerHeight - 16 };
          if (top < view.bottom && bottom > view.top)
            lift.current.by += liftFor(top - lift.current.by, height, view);
          want -= lift.current.by;
        }
        items.push({ key, want, height });
      }
      const next = placeNotes(items, active);
      setTops((old) =>
        old.size === next.size && [...next].every(([key, top]) => old.get(key) === top)
          ? old
          : next,
      );
    };
    place();
    const watch = new ResizeObserver(place);
    watch.observe(book);
    box.querySelectorAll("[data-note]").forEach((element) => watch.observe(element));
    return () => watch.disconnect();
  }, [notes, active, text]);

  return (
    <aside ref={margin} aria-label="Margin" className="relative">
      {notes.map((note) => (
        <div
          key={note.key}
          data-note={note.key}
          data-anchor={note.passageId}
          className="absolute inset-x-0 transition-[top] duration-500 ease-out"
          style={{
            top: tops.get(note.key) ?? 0,
            visibility: tops.has(note.key) ? "visible" : "hidden",
          }}
        >
          {note.content}
        </div>
      ))}
    </aside>
  );
}
