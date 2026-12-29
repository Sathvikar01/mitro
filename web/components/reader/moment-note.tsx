import Link from "next/link";

import { JournalIcon } from "@/components/icons";
import { dayOf } from "@/components/said";
import { Button, buttonVariants } from "@/components/ui/button";
import { languageOf } from "@/lib/languages";
import { FRAMES } from "@/lib/moments";
import { placeIn } from "@/lib/today";
import type { Moment } from "@/lib/types";

/** An earlier thought of the reader beside the page that it belongs to. */
export function MomentNote({
  moment: { relation, quote, page },
  bookId,
  onPlace,
  onDismiss,
}: {
  moment: Moment;
  /** The open book. */
  bookId: string;
  onPlace: (seq: number) => void;
  onDismiss: () => void;
}) {
  const { book_id, book_title, chapter_title, seq, words } = page;
  const about = [dayOf(page), chapter_title, book_id !== bookId && book_title].filter(Boolean);
  const go = "Go to that place";
  return (
    <section aria-label={FRAMES[relation]}>
      <h3 className="text-sand-text flex items-center gap-2 text-sm font-medium">
        <JournalIcon className="size-4" /> {FRAMES[relation]}
      </h3>
      <blockquote
        lang={languageOf(words)}
        className="mt-1 text-pretty break-words whitespace-pre-line"
      >
        {words}
      </blockquote>
      <p className="text-soft text-small mt-1">{about.join(", ")}</p>
      <p lang="en" className="font-book mt-3 text-lg leading-snug">
        <mark className="mark">{quote}</mark>
      </p>
      <div className="mt-1 -ml-3 flex flex-wrap">
        {book_id === bookId && seq && (
          <Button variant="ghost" className="text-voice px-3 text-sm" onClick={() => onPlace(seq)}>
            {go}
          </Button>
        )}
        {book_id && book_id !== bookId && (
          <Link
            href={placeIn(book_id, seq ?? undefined)}
            className={buttonVariants({ variant: "ghost", className: "text-voice px-3 text-sm" })}
          >
            {go}
          </Link>
        )}
        <Button variant="ghost" className="px-3 text-sm" onClick={onDismiss}>
          Not now
        </Button>
      </div>
    </section>
  );
}
