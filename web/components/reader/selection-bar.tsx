"use client";

import { type RefObject, useEffect, useRef, useState } from "react";

import { AskIcon, ExplainIcon, HighlightIcon, NoteIcon, TranslateIcon } from "@/components/icons";
import { useMedia } from "@/lib/stored";
import { pickedText } from "@/lib/text";
import type { Passage, PickedText } from "@/lib/types";

export type SelectionAction = "highlight" | "note" | "explain" | "translate" | "ask";

const ACTIONS: { id: SelectionAction; name: string; icon: typeof AskIcon }[] = [
  { id: "highlight", name: "Highlight", icon: HighlightIcon },
  { id: "note", name: "Note", icon: NoteIcon },
  { id: "explain", name: "Explain", icon: ExplainIcon },
  { id: "translate", name: "Translate", icon: TranslateIcon },
  { id: "ask", name: "Ask", icon: AskIcon },
];

type Props = {
  root: RefObject<HTMLElement | null>;
  passages: Passage[];
  onAction: (action: SelectionAction, picked: PickedText) => void;
};

export function SelectionBar({ root, passages, onAction }: Props) {
  const [found, setFound] = useState<{
    picked: PickedText;
    rect: DOMRect;
    scrolled: number;
  } | null>(null);
  // Phones show their own menu above the selection, so the bar goes to the bottom there.
  const floats = useMedia("(hover: hover) and (min-width: 40rem)");

  const bar = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const look = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (bar.current?.contains(document.activeElement)) return;
        const selection = document.getSelection();
        const range = selection?.rangeCount ? selection.getRangeAt(0) : null;
        const inBook = range && !range.collapsed && root.current?.contains(range.startContainer);
        const picked = inBook ? pickedText(range, root.current!, passages) : null;
        // The place is measured once, so it needs the scroll of that same moment.
        const scrolled = window.scrollY;
        setFound(
          picked && range ? { picked, rect: range.getBoundingClientRect(), scrolled } : null,
        );
      }, 180);
    };
    document.addEventListener("selectionchange", look);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("selectionchange", look);
    };
  }, [passages, root]);

  // The bar stands at the end of the page. The Tab key goes from the words to it at once.
  useEffect(() => {
    if (!found) return;
    const enter = (event: KeyboardEvent) => {
      const inside = bar.current?.contains(document.activeElement);
      if (event.key === "Tab" && !event.shiftKey && !inside) {
        event.preventDefault();
        bar.current?.querySelector("button")?.focus({ preventScroll: true });
      } else if (event.key === "Escape") {
        document.getSelection()?.removeAllRanges();
        setFound(null);
      }
    };
    document.addEventListener("keydown", enter);
    return () => document.removeEventListener("keydown", enter);
  }, [found]);

  const news = (
    <p role="status" className="sr-only">
      {found && "Text selected. Press Tab for the tools."}
    </p>
  );
  if (!found) return news;
  const { picked, rect, scrolled } = found;
  const above = rect.top > 120;
  const style = floats
    ? {
        top: scrolled + (above ? rect.top - 62 : rect.bottom + 10),
        left: Math.min(window.innerWidth - 290, Math.max(290, rect.left + rect.width / 2)),
      }
    : undefined;
  return (
    <>
      {news}
      <div
        ref={bar}
        role="toolbar"
        aria-label="Selected text"
        style={style}
        className={
          floats
            ? "bar absolute z-40 flex -translate-x-1/2 rounded-lg bg-[#163d3c] p-1 text-[#eef6f4] shadow-(--lift)"
            : "bar fixed inset-x-0 bottom-0 z-40 flex justify-around bg-[#163d3c] px-1 pt-1.5 pb-[max(0.5rem,env(safe-area-inset-bottom))] text-[#eef6f4]"
        }
        // Pressing a button must not clear the selection before the click arrives.
        onPointerDown={(event) => event.preventDefault()}
      >
        {ACTIONS.map(({ id, name, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => {
              onAction(id, picked);
              document.getSelection()?.removeAllRanges();
              setFound(null);
            }}
            className="flex min-h-11 items-center gap-1.5 rounded-md px-3 text-[0.9375rem] transition-colors duration-200 hover:bg-[#80d1cf] hover:text-[#14302f] focus-visible:outline-[#80d1cf] max-sm:flex-col max-sm:gap-0.5 max-sm:px-2 max-sm:py-1 max-sm:text-[0.875rem]"
          >
            <Icon className="size-4.5" aria-hidden />
            {name}
          </button>
        ))}
      </div>
    </>
  );
}
