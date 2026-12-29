"use client";

import { type RefObject, useEffect, useRef, useState } from "react";

import {
  AskIcon,
  ExplainIcon,
  HighlightIcon,
  JournalIcon,
  NoteIcon,
  TranslateIcon,
} from "@/components/icons";
import { focusOn } from "@/lib/focus";
import { useMedia } from "@/lib/stored";
import { isFewWords, pickedText } from "@/lib/text";
import type { Passage, PickedText } from "@/lib/types";
import { useWords } from "@/lib/words";
import { READER } from "@/lib/words/reader";

import { WordCard } from "./word-card";

export type SelectionAction = "highlight" | "note" | "explain" | "translate" | "ask";

const ACTIONS = [
  { id: "highlight", name: "highlight", icon: HighlightIcon },
  { id: "note", name: "note", icon: NoteIcon },
  { id: "explain", name: "explain", icon: ExplainIcon },
  { id: "translate", name: "translate", icon: TranslateIcon },
  { id: "ask", name: "askShort", icon: AskIcon },
] as const;

/** For a word, its meaning in the language of the reader takes the place of a translation. */
const WORD_ACTIONS = [
  { id: "meaning", name: "wordMeaning", icon: JournalIcon },
  ...ACTIONS.filter(({ id }) => id !== "translate"),
] as const;

/** The tools beside the text, in pixels. */
const WIDTH = 140;
const HEIGHT = 228;
/** The card of a word, in pixels. */
const CARD_WIDTH = 288;
const CARD_HEIGHT = 230;

type Found = { picked: PickedText; rect: DOMRect; scrolled: number };

type Props = {
  bookId: string;
  root: RefObject<HTMLElement | null>;
  passages: Passage[];
  /** The first visit points at this tool. */
  next: SelectionAction | null;
  onAction: (action: SelectionAction, picked: PickedText) => void;
  /** Words are selected now, or not any more. */
  onSelected: (selected: boolean) => void;
};

export function SelectionBar({ bookId, root, passages, next: first, onAction, onSelected }: Props) {
  const { t, lang } = useWords(READER);
  const [found, setFound] = useState<Found | null>(null);
  const [word, setWord] = useState<Found | null>(null); // Its card is open.
  // Phones show their own menu above the selection, so the bar goes to the bottom there.
  const floats = useMedia("(hover: hover) and (min-width: 40rem)");

  const bar = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLDivElement>(null);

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
        if (picked) setWord(null);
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
        event.preventDefault();
        document.getSelection()?.removeAllRanges();
        focusOn(passageOf(root.current, found));
        setFound(null);
      }
    };
    document.addEventListener("keydown", enter);
    return () => document.removeEventListener("keydown", enter);
  }, [found, root]);

  // The card is not a dialog: the first tap on the page, or Escape, puts it away.
  useEffect(() => {
    if (!word) return;
    const close = () => setWord(null);
    const press = (event: PointerEvent) => {
      if (!card.current?.contains(event.target as Node)) close();
    };
    const leave = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      event.preventDefault();
      focusOn(passageOf(root.current, word));
      close();
    };
    document.addEventListener("pointerdown", press);
    document.addEventListener("keydown", leave);
    return () => {
      document.removeEventListener("pointerdown", press);
      document.removeEventListener("keydown", leave);
    };
  }, [word, root]);

  const selected = found !== null || word !== null;
  useEffect(() => onSelected(selected), [selected, onSelected]);

  const news = (
    <p role="status" lang={lang} className="sr-only">
      {found && t.selected}
    </p>
  );
  if (word && !found) {
    const { picked, rect, scrolled } = word;
    const below = rect.bottom + CARD_HEIGHT < window.innerHeight;
    const middle = rect.left + rect.width / 2;
    const half = CARD_WIDTH / 2 + 8;
    return (
      <>
        {news}
        <WordCard
          key={`${picked.selections[0].passage_id} ${picked.selections[0].start_offset}`}
          card={card}
          bookId={bookId}
          picked={picked}
          floats={floats}
          style={
            floats
              ? {
                  top: scrolled + (below ? rect.bottom + 10 : rect.top - 10),
                  left: Math.min(window.innerWidth - half, Math.max(half, middle)),
                  translate: below ? "-50% 0" : "-50% -100%",
                }
              : undefined
          }
          onMore={() => {
            setWord(null);
            onAction("explain", picked);
          }}
          onClose={() => {
            setWord(null);
            focusOn(passageOf(root.current, word));
          }}
        />
      </>
    );
  }
  if (!found) return news;
  const { picked, rect, scrolled } = found;
  // Beside the text the tools hide no words. A window without that room has them above the line.
  const edge = root.current?.getBoundingClientRect().right ?? 0;
  const beside = floats && window.innerWidth - edge >= WIDTH + 16;
  const style = beside
    ? {
        top: scrolled + Math.max(72, Math.min(rect.top - 8, window.innerHeight - HEIGHT - 16)),
        left: Math.min(edge + 24, window.innerWidth - WIDTH - 8),
        minWidth: WIDTH,
      }
    : floats
      ? {
          top: scrolled + (rect.top > 120 ? rect.top - 62 : rect.bottom + 10),
          left: Math.min(window.innerWidth - 290, Math.max(290, rect.left + rect.width / 2)),
        }
      : undefined;
  return (
    <>
      {news}
      <div
        ref={bar}
        role="toolbar"
        lang={lang}
        aria-label={t.selectedText}
        style={style}
        aria-orientation={beside ? "vertical" : "horizontal"}
        className={`bar text-on-teal bg-teal z-40 flex ${
          beside
            ? "absolute flex-col rounded-lg p-1 shadow-(--lift)"
            : floats
              ? "absolute -translate-x-1/2 rounded-lg p-1 shadow-(--lift)"
              : "fixed inset-x-0 bottom-0 justify-around px-1 pt-1.5 pb-[max(0.5rem,env(safe-area-inset-bottom))]"
        }`}
        // Pressing a button must not clear the selection before the click arrives.
        onPointerDown={(event) => event.preventDefault()}
        onKeyDown={(event) => {
          const controls = Array.from(event.currentTarget.querySelectorAll("button"));
          const index = controls.findIndex((button) => button === event.target);
          const previous = beside ? "ArrowUp" : "ArrowLeft";
          const next = beside ? "ArrowDown" : "ArrowRight";
          const step = event.key === previous ? -1 : event.key === next ? 1 : 0;
          if (!step) return;
          event.preventDefault();
          controls[(index + step + controls.length) % controls.length]?.focus({
            preventScroll: true,
          });
        }}
      >
        {(isFewWords(picked) ? WORD_ACTIONS : ACTIONS).map(({ id, name, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => {
              if (id === "meaning") setWord(found);
              else onAction(id, picked);
              document.getSelection()?.removeAllRanges();
              setFound(null);
            }}
            className={`text-small hover:bg-voice focus-visible:outline-on-teal flex min-h-11 items-center gap-2 rounded-md px-3 whitespace-nowrap transition-colors duration-200 focus-visible:-outline-offset-3 max-sm:min-w-0 max-sm:flex-1 max-sm:flex-col max-sm:gap-0.5 max-sm:px-0.5 max-sm:py-1 max-sm:text-xs ${id === first ? "ring-on-teal ring-2 ring-inset" : ""}`}
          >
            <Icon className="size-4.5" />
            {t[name]}
          </button>
        ))}
      </div>
    </>
  );
}

const passageOf = (root: HTMLElement | null, { picked }: Found) =>
  root?.querySelector<HTMLElement>(`[data-passage="${picked.selections[0].passage_id}"]`);
