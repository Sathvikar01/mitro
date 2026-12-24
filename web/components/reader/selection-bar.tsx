"use client";

import { Highlighter, Languages, Lightbulb, MessageCircleQuestion, StickyNote } from "lucide-react";
import { type RefObject, useEffect, useState } from "react";

import { useMedia } from "@/lib/stored";
import { pickedText } from "@/lib/text";
import type { Passage, PickedText } from "@/lib/types";

export type SelectionAction = "highlight" | "note" | "explain" | "translate" | "ask";

const ACTIONS: { id: SelectionAction; name: string; icon: typeof Highlighter }[] = [
  { id: "highlight", name: "Highlight", icon: Highlighter },
  { id: "note", name: "Note", icon: StickyNote },
  { id: "explain", name: "Explain", icon: Lightbulb },
  { id: "translate", name: "Translate", icon: Languages },
  { id: "ask", name: "Ask", icon: MessageCircleQuestion },
];

type Props = {
  root: RefObject<HTMLElement | null>;
  passages: Passage[];
  onAction: (action: SelectionAction, picked: PickedText) => void;
};

export function SelectionBar({ root, passages, onAction }: Props) {
  const [found, setFound] = useState<{ picked: PickedText; rect: DOMRect } | null>(null);
  // Phones show their own menu above the selection, so the bar goes to the bottom there.
  const floats = useMedia("(hover: hover) and (min-width: 40rem)");

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const look = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        const selection = document.getSelection();
        const range = selection?.rangeCount ? selection.getRangeAt(0) : null;
        const inBook = range && !range.collapsed && root.current?.contains(range.startContainer);
        const picked = inBook ? pickedText(range, root.current!, passages) : null;
        setFound(picked && range ? { picked, rect: range.getBoundingClientRect() } : null);
      }, 180);
    };
    document.addEventListener("selectionchange", look);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("selectionchange", look);
    };
  }, [passages, root]);

  if (!found) return null;
  const { picked, rect } = found;
  const above = rect.top > 120;
  const style = floats
    ? {
        top: window.scrollY + (above ? rect.top - 56 : rect.bottom + 10),
        left: Math.min(window.innerWidth - 270, Math.max(270, rect.left + rect.width / 2)),
      }
    : undefined;
  return (
    <div
      role="toolbar"
      aria-label="Selected text"
      style={style}
      className={
        floats
          ? "bg-ink text-page animate-in fade-in absolute z-40 flex -translate-x-1/2 rounded-lg p-1 duration-150"
          : "bg-ink text-page animate-in slide-in-from-bottom fixed inset-x-0 bottom-0 z-40 flex justify-around px-1 pt-1 pb-[max(0.5rem,env(safe-area-inset-bottom))] duration-150"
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
          className="hover:bg-page/15 focus-visible:outline-haldi flex items-center gap-1.5 rounded-md px-2.5 py-2 text-[0.9375rem] focus-visible:outline-2 max-sm:flex-col max-sm:gap-0.5 max-sm:text-sm"
        >
          <Icon className="size-4.5" aria-hidden />
          {name}
        </button>
      ))}
    </div>
  );
}
