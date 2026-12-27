"use client";

import { type ReactNode, type RefObject, useLayoutEffect, useRef, useState } from "react";

import { type MarginItem, placeNotes } from "@/lib/margin";

export type Note = { key: string; passageId: string; content: ReactNode };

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
        items.push({
          key: element.dataset.note!,
          want: passage.getBoundingClientRect().top - zero,
          height: element.offsetHeight,
        });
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
