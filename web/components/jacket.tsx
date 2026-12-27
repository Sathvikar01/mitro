import { type CSSProperties, ViewTransition } from "react";

import { languageOf } from "@/lib/memory";
import { percentRead } from "@/lib/text";
import type { Book } from "@/lib/types";

const TONES = ["aqua", "teal", "sand", "ink", "mist"];

/** The same number for the same book, on every device. */
function numberOf(text: string): number {
  let number = 7;
  for (const letter of text) number = (number * 31 + letter.codePointAt(0)!) >>> 0;
  return number;
}

/**
 * Imported files have no cover, so each book gets one: its title, and the rings of one drop of
 * water. The place of the drop comes from the book. The ribbon hangs as deep as the reader is.
 */
export function Jacket({
  book,
  moves = true,
  className = "",
}: {
  book: Pick<Book, "id" | "title" | "author" | "furthest_seq" | "passage_count">;
  /** One jacket of a book on a page can move to the next page. A second one must not. */
  moves?: boolean;
  className?: string;
}) {
  const number = numberOf(book.id + book.title);
  const x = 20 + (number % 61);
  const y = 74 + ((number >>> 6) % 56);
  const read = percentRead(book.furthest_seq, book.passage_count);
  const long = Math.max(...book.title.split(/\s+/).map((word) => word.length));
  const size = Math.min(book.title.length > 34 ? 11 : 14.5, 118 / Math.max(long, 6));
  const jacket = (
    <span
      className={`jacket ${className}`}
      data-tone={TONES[(number >>> 3) % TONES.length]}
      aria-hidden
    >
      <span className="jacket-pages" />
      <span className="jacket-cover">
        <svg viewBox="0 0 100 150" className="jacket-rings">
          {Array.from({ length: 11 }, (_, ring) => (
            <circle
              key={ring}
              cx={x}
              cy={y}
              r={2.5 + ring * 5.2 + ring * ring * 0.55}
              strokeWidth={0.95 - ring * 0.055}
              opacity={0.75 - ring * 0.055}
            />
          ))}
        </svg>
        <span
          lang={languageOf(book.title)}
          className="font-book relative line-clamp-5 pr-[8cqw] font-medium text-balance break-words"
          style={{ fontSize: `${size}cqw`, lineHeight: 1.08, letterSpacing: "-0.02em" }}
        >
          {book.title}
        </span>
        <span className="relative mt-auto line-clamp-2 text-[6.2cqw] leading-tight">
          {book.author}
        </span>
      </span>
      {read > 0 && (
        <span className="jacket-ribbon" style={{ "--read": `${read}%` } as CSSProperties} />
      )}
    </span>
  );
  return moves ? (
    <ViewTransition name={`book-${book.id}`} share="jacket-move" default="none">
      {jacket}
    </ViewTransition>
  ) : (
    jacket
  );
}
