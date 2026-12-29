import Link from "next/link";

import { languageOf } from "@/lib/languages";
import { whatYouDid } from "@/lib/memory";
import type { Evidence } from "@/lib/types";

const date = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "long", year: "numeric" });

/** The reader's own words, and the words and the place of the book that they are about. */
export function Proof({ event, onPlace }: { event: Evidence; onPlace?: () => void }) {
  const place = [event.book_title, event.chapter_title].filter(Boolean).join(", ");
  return (
    <>
      <p className="text-soft text-small">
        {whatYouDid(event)}, {date.format(new Date(event.created_at))}
      </p>
      {event.words && (
        <p lang={languageOf(event.words)} className="mt-1 break-words">
          {event.words}
        </p>
      )}
      {event.about && (
        <p lang="en" className="font-book mt-2 text-lg">
          <mark className="mark">{event.about}</mark>
        </p>
      )}
      {place && event.book_id && (
        <p className="text-small mt-2">
          <Link
            href={`/read/${event.book_id}${event.seq ? `?at=${event.seq}` : ""}`}
            className="link tap"
            onClick={onPlace}
          >
            {place}
          </Link>
        </p>
      )}
    </>
  );
}
