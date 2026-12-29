"use client";

import { memo, type ReactNode } from "react";

import { AskIcon, JournalIcon } from "@/components/icons";
import { type Mark, segments, sharing } from "@/lib/text";
import type { Passage } from "@/lib/types";

type Props = {
  passages: Passage[];
  marks: Map<string, Mark[]>;
  asked: Map<string, number>;
  /** The paragraph where this reading session began. */
  openedAt: number | null;
  /** The last passage of today's plan. */
  stopAfter: number | null;
  /** The guide of the first visit, and the passage that it stands above. */
  guide: ReactNode;
  guideAt: string | null;
  /** The passage with an earlier thought of the reader beside it, and what that thought is to it. */
  noticedAt: string | null;
  noticed: string;
  onMark: (id: string) => void;
  onAsked: (passageId: string) => void;
  onNoticed: () => void;
};

/** The book itself. Every [data-passage] element holds the exact passage text and nothing else. */
export const ChapterText = memo(function ChapterText({
  passages,
  marks,
  asked,
  openedAt,
  stopAfter,
  guide,
  guideAt,
  noticedAt,
  noticed,
  onMark,
  onAsked,
  onNoticed,
}: Props) {
  const text = passages.findIndex((passage) => passage.kind !== "heading");
  return passages.map((passage, index) => {
    const count = asked.get(passage.id);
    return (
      <div key={passage.id} className="relative">
        {passage.seq === openedAt && index > 0 && (
          <svg
            viewBox="0 0 14 20"
            className="text-sand-text absolute top-[0.34em] -left-4 w-2.5 fill-current sm:-left-6 sm:w-3"
            role="img"
            aria-label="You left off here"
          >
            <title>You left off here</title>
            <path d="M1 2a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17l-6-4-6 4z" />
          </svg>
        )}
        {passage.id === guideAt && guide}
        <PassageText
          passage={passage}
          marks={marks.get(passage.id) ?? []}
          starts={index === text && index > 0}
          onMark={onMark}
        />
        {count && (
          <button
            type="button"
            onClick={() => onAsked(passage.id)}
            aria-label={`${count} ${count === 1 ? "answer" : "answers"} from Mitro here`}
            className="text-voice absolute -top-1 -right-6 grid h-11 w-7 place-items-center sm:-right-12 sm:w-11 min-[70rem]:hidden"
          >
            <AskIcon className="size-4.5" />
          </button>
        )}
        {passage.id === noticedAt && (
          <button
            type="button"
            onClick={onNoticed}
            aria-label={`${noticed} Open your earlier words`}
            aria-haspopup="dialog"
            className={`text-sand-text animate-in fade-in absolute -right-6 grid h-11 w-7 place-items-center duration-700 sm:-right-12 sm:w-11 min-[70rem]:hidden ${count ? "top-9" : "-top-1"}`}
          >
            <JournalIcon className="size-4.5" />
          </button>
        )}
        {passage.seq === stopAfter && (
          <div
            role="note"
            className="text-sand-text text-small mt-[1.4em] mb-[1.6em] flex items-center gap-4 font-sans leading-normal select-none"
          >
            <span aria-hidden className="bg-sand h-px flex-1" />
            Your stop for today
            <span aria-hidden className="bg-sand h-px flex-1" />
          </div>
        )}
      </div>
    );
  });
});

function labelOf(mark: Mark, words: string, count: number): string {
  const label = `${mark.note ? "Your note on" : "Your highlight"}: ${words}`;
  return count > 1 ? `${label}. ${count} highlights share these words` : label;
}
/** "CHAPTER II." in front of the name of the chapter. It gets a line of its own. */
const NUMBER = /^(?:chapter|book|part|canto|section)\s+[\divxlcdm]+[.:]?\s+(?=\S)/i;

function PassageText({
  passage,
  marks,
  starts,
  onMark,
}: {
  passage: Passage;
  marks: Mark[];
  /** The first text of the chapter. */
  starts: boolean;
  onMark: (id: string) => void;
}) {
  const words = (content: string, inside: Mark[]) =>
    segments(content, inside).map((segment, index) =>
      segment.mark ? (
        <mark
          key={index}
          className="mark"
          data-note={segment.mark.note}
          data-pending={segment.mark.pending}
          {...(!segment.mark.pending && {
            role: "button",
            tabIndex: 0,
            "aria-label": labelOf(segment.mark, segment.text, sharing(inside, segment.mark).length),
            onClick: () => window.getSelection()?.isCollapsed && onMark(segment.mark!.id),
            onKeyDown: (event: React.KeyboardEvent) => {
              if (event.key !== "Enter" && event.key !== " ") return;
              event.preventDefault(); // The space key also scrolls the page.
              onMark(segment.mark!.id);
            },
          })}
        >
          {segment.text}
        </mark>
      ) : (
        segment.text
      ),
    );
  const data = { "data-passage": passage.id, "data-seq": passage.seq };
  if (passage.kind === "heading") {
    const cut = NUMBER.exec(passage.content)?.[0].length ?? 0;
    const after = marks.map((m) => ({ ...m, start: m.start - cut, end: m.end - cut }));
    return (
      <h2
        {...data}
        className="mt-[0.4em] mb-[0.85em] text-[1.85em] leading-[1.1] font-[420] tracking-[-0.025em] sm:text-[2.25em]"
      >
        {cut > 0 && (
          <span className="text-voice mb-[1.1em] block font-sans text-[max(0.8125rem,0.31em)] leading-normal font-semibold tracking-[0.16em] uppercase">
            {words(passage.content.slice(0, cut), marks)}
          </span>
        )}
        {words(passage.content.slice(cut), after)}
      </h2>
    );
  }
  const text = words(passage.content, marks);
  if (passage.kind === "break") {
    return (
      <p {...data} role="separator" className="text-soft text-center">
        {passage.content}
      </p>
    );
  }
  return (
    <p
      {...data}
      className={
        passage.kind === "verse" ? "pl-[1.5em] whitespace-pre-line" : starts ? "starts" : undefined
      }
      // A very long paragraph is stored in parts. The later parts follow without a gap.
      style={(passage.source_location.part ?? 1) > 1 ? { marginTop: 0 } : undefined}
    >
      {text}
    </p>
  );
}
