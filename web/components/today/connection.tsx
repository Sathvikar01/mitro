"use client";

import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { messageOf, send } from "@/lib/api";
import { placeIn } from "@/lib/today";
import type { Connection, ConnectionSide } from "@/lib/types";

/** Two books side by side. The books, the reader and Serene each speak in their own ink. */
export function ConnectionView({
  connection,
  onDismissed,
}: {
  connection: Connection;
  onDismissed: () => Promise<unknown> | void;
}) {
  const [busy, setBusy] = useState(false);
  const { a, b, note, memory_id, idea, language } = connection;

  async function dismiss() {
    setBusy(true);
    try {
      await send("POST", `/connections/${connection.id}/dismissal`);
      toast("Removed. Serene will not connect these two passages again.");
      await onDismissed();
    } catch (problem) {
      toast.error(messageOf(problem));
      setBusy(false);
    }
  }

  return (
    <article
      aria-label={`${a.book_title} and ${b.book_title}`}
      className="bg-page rounded-lg px-6 py-7 sm:px-10"
    >
      <div className="grid gap-x-10 gap-y-6 md:grid-cols-2">
        <Side side={a} />
        <Side side={b} />
      </div>
      {note && (
        <div className="mt-6">
          <h3 className="text-ink-soft text-[0.9375rem]">From your own words</h3>
          <p lang={language} className="mt-1">
            {memory_id ? (
              <Link href={`/memory#${memory_id}`} className="mark px-1 underline-offset-4">
                {note}
              </Link>
            ) : (
              <span className="mark cursor-auto px-1">{note}</span>
            )}
          </p>
        </div>
      )}
      <div className="border-rule mt-6 border-t pt-5">
        <h3 className="text-ink-soft text-[0.9375rem]">Serene’s idea. Neither book says this.</h3>
        <p
          lang={language}
          className="font-book text-peacock mt-1 max-w-[38rem] text-[1.1875rem] leading-relaxed"
        >
          {idea}
        </p>
        <Button
          variant="outline"
          size="lg"
          className="mt-4"
          disabled={busy}
          aria-label={`This does not fit: ${a.book_title} and ${b.book_title}`}
          onClick={dismiss}
        >
          This does not fit
        </Button>
      </div>
    </article>
  );
}

function Side({ side }: { side: ConnectionSide }) {
  return (
    <figure className="min-w-0">
      <blockquote lang="en" className="font-book text-[1.1875rem] leading-relaxed break-words">
        “{side.quote}”
      </blockquote>
      <figcaption className="mt-2 text-[0.9375rem]">
        <Link
          href={placeIn(side.book_id, side.seq)}
          className="text-ink-soft hover:text-peacock underline decoration-transparent underline-offset-4 hover:decoration-current"
        >
          {side.book_title}, {side.chapter_title}
        </Link>
      </figcaption>
    </figure>
  );
}
