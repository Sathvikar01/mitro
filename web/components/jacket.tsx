import Image from "next/image";
import { type CSSProperties, ViewTransition } from "react";

import { languageOf } from "@/lib/languages";
import { percentRead } from "@/lib/text";
import type { Book } from "@/lib/types";

const TONES = ["aqua", "teal", "sand", "ink", "mist"];

/** The same number for the same book, on every device. */
function numberOf(text: string): number {
  let number = 30406; // With this start, the two first books look different from each other.
  for (const letter of text) number = (number * 31 + letter.codePointAt(0)!) >>> 0;
  return number;
}

/** Four drawings of water: one drop, two drops, a tide, and the moon on a still surface. */
function Drawing({ number }: { number: number }) {
  const x = 20 + (number % 61);
  const y = 74 + ((number >>> 6) % 40);
  const drop = (cx: number, cy: number, rings: number) =>
    Array.from({ length: rings }, (_, ring) => (
      <circle
        key={`${cx} ${ring}`}
        cx={cx}
        cy={cy}
        r={2.5 + ring * 5.2 + ring * ring * 0.55}
        strokeWidth={0.95 - ring * 0.055}
        opacity={0.75 - ring * 0.055}
      />
    ));
  switch ((number >>> 9) % 4) {
    case 0:
      return drop(x, y, 11);
    case 1:
      return [...drop(16 + (number % 14), 78, 9), ...drop(72 + (number % 13), 106, 9)];
    case 2:
      return Array.from({ length: 11 }, (_, line) => {
        const high = 9 - line * 0.7;
        const from = -((number + line * 9) % 50);
        return (
          <path
            key={line}
            d={`M${from} ${72 + line * 5.4}q12.5 ${-high} 25 0${"t25 0".repeat(6)}`}
            strokeWidth={0.95 - line * 0.045}
            opacity={0.8 - line * 0.05}
          />
        );
      });
    default:
      return (
        <>
          <circle cx={x} cy={76} r={13} fill="currentColor" stroke="none" opacity={0.85} />
          {Array.from({ length: 10 }, (_, line) => {
            const half = 9 + ((number >>> line) % 7) * 2.6 + line * 1.5;
            return (
              <path
                key={line}
                d={`M${x - half} ${95 + line * 4}h${half * 2}`}
                strokeWidth={1.3 - line * 0.07}
                strokeLinecap="round"
                opacity={0.8 - line * 0.05}
              />
            );
          })}
        </>
      );
  }
}

/** The title without its marks: the same book has the same jacket on every page and device. */
const plain = (title: string) => title.toLowerCase().replace(/[^\p{L}\p{M}\p{N}]/gu, "");

/**
 * Imported files have no cover, so each book gets one: its title and a drawing of water,
 * in a colour of its own. The ribbon hangs as deep as the reader is.
 */
export function Jacket({
  book,
  moves = true,
  preload = false,
  sizes = "(min-width: 40rem) 16rem, 48vw",
  className = "",
}: {
  book: Pick<Book, "id" | "title" | "author" | "furthest_seq" | "passage_count">;
  /** One jacket of a book on a page can move to the next page. A second one must not. */
  moves?: boolean;
  /** For a cover in the first view of a public page only. */
  preload?: boolean;
  /** How wide the jacket is, so that a small one does not load a large picture. */
  sizes?: string;
  className?: string;
}) {
  const title = plain(book.title);
  const number = numberOf(title);
  const cover =
    title === "alicesadventuresinwonderland"
      ? "/art/alice.webp"
      : title === "thehomeandtheworld"
        ? "/art/home.webp"
        : null;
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
          <Drawing number={number} />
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
        {/* The picture lies on the drawn cover, so the title is there until the picture comes. */}
        {cover && (
          <Image
            src={cover}
            alt=""
            fill
            sizes={sizes}
            preload={preload}
            loading={preload ? undefined : "eager"}
          />
        )}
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
