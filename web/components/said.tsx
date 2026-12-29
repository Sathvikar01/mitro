import Link from "next/link";

import { languageOf } from "@/lib/languages";
import { placeIn } from "@/lib/today";
import type { Said } from "@/lib/types";

const date = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "long", year: "numeric" });
export const dayOf = (said: Said) => date.format(new Date(said.said_at));

/** The exact words of the reader, with their day and the place that they belong to. */
export function SaidView({
  said,
  label,
  books,
  large = false,
}: {
  said: Said;
  label?: string;
  /** The names of the books, in which two editions differ. */
  books?: Map<string, string>;
  large?: boolean;
}) {
  const book = books?.get(said.book_id ?? "") ?? said.book_title;
  const place = [book, said.chapter_title].filter(Boolean).join(", ");
  return (
    <figure className="min-w-0">
      {label && <p className="text-sand-text text-small mb-1 font-medium">{label}</p>}
      <blockquote
        lang={languageOf(said.words)}
        className={`font-book text-pretty break-words whitespace-pre-line ${large ? "text-[1.375rem] leading-relaxed" : "text-lg"}`}
      >
        {said.words}
      </blockquote>
      <figcaption className="text-soft text-small mt-1">
        <time dateTime={said.said_at}>{dayOf(said)}</time>
        {place && ", "}
        {place && said.book_id ? (
          <Link href={placeIn(said.book_id, said.seq ?? undefined)} className="link tap">
            {place}
          </Link>
        ) : (
          place
        )}
      </figcaption>
    </figure>
  );
}
