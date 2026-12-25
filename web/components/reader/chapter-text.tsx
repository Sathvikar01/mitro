"use client";

import { MessageCircle } from "lucide-react";
import { memo } from "react";

import { type Mark, segments } from "@/lib/text";
import type { Passage } from "@/lib/types";

type Props = {
  passages: Passage[];
  marks: Map<string, Mark[]>;
  asked: Map<string, number>;
  /** The last passage of today's plan. */
  stopAfter: number | null;
  onMark: (id: string) => void;
  onAsked: (passageId: string) => void;
};

/** The book itself. Every [data-passage] element holds the exact passage text and nothing else. */
export const ChapterText = memo(function ChapterText({
  passages,
  marks,
  asked,
  stopAfter,
  onMark,
  onAsked,
}: Props) {
  return passages.map((passage) => {
    const count = asked.get(passage.id);
    return (
      <div key={passage.id} className="relative">
        <PassageText passage={passage} marks={marks.get(passage.id) ?? []} onMark={onMark} />
        {count && (
          <button
            type="button"
            onClick={() => onAsked(passage.id)}
            aria-label={`${count} ${count === 1 ? "answer" : "answers"} from Serene here`}
            className="text-peacock absolute top-0 -right-5 p-1 sm:-right-9 min-[70rem]:hidden"
          >
            <MessageCircle className="size-4" />
          </button>
        )}
        {passage.seq === stopAfter && (
          <div
            role="note"
            className="text-ink-soft mt-[1.4em] mb-[1.6em] flex items-center gap-4 font-sans text-[0.9375rem] leading-normal select-none"
          >
            <span aria-hidden className="bg-haldi h-0.5 flex-1" />
            Your stop for today
            <span aria-hidden className="bg-haldi h-0.5 flex-1" />
          </div>
        )}
      </div>
    );
  });
});

function PassageText({
  passage,
  marks,
  onMark,
}: {
  passage: Passage;
  marks: Mark[];
  onMark: (id: string) => void;
}) {
  const text = segments(passage.content, marks).map((segment, index) =>
    segment.mark ? (
      <mark
        key={index}
        className="mark"
        data-note={segment.mark.note}
        data-pending={segment.mark.pending}
        {...(!segment.mark.pending && {
          role: "button",
          tabIndex: 0,
          "aria-label": `${segment.mark.note ? "Your note on" : "Your highlight"}: ${segment.text}`,
          onClick: () => window.getSelection()?.isCollapsed && onMark(segment.mark!.id),
          onKeyDown: (event: React.KeyboardEvent) => {
            if (event.key === "Enter") onMark(segment.mark!.id);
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
    return (
      <h2 {...data} className="mt-[1.6em] text-[1.35em] leading-snug first:mt-0">
        {text}
      </h2>
    );
  }
  if (passage.kind === "break") {
    return (
      <p {...data} role="separator" className="text-ink-soft text-center">
        {passage.content}
      </p>
    );
  }
  return (
    <p
      {...data}
      className={passage.kind === "verse" ? "pl-[1.5em] whitespace-pre-line" : undefined}
      // A very long paragraph is stored in parts. The later parts follow without a gap.
      style={(passage.source_location.part ?? 1) > 1 ? { marginTop: 0 } : undefined}
    >
      {text}
    </p>
  );
}
