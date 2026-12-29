"use client";

import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { messageOf, send } from "@/lib/api";
import { SPREAD } from "@/lib/column";
import { languageOf } from "@/lib/languages";
import { placeIn } from "@/lib/today";
import type { Connection, ConnectionSide } from "@/lib/types";
import { useWords } from "@/lib/words";
import { JOURNAL } from "@/lib/words/pages";

/** Two books, one after the other. The margin has what Mitro thinks, and the way to say no. */
export function ConnectionView({
  connection,
  onDismissed,
}: {
  connection: Connection;
  onDismissed: () => Promise<unknown> | void;
}) {
  const { t, lang } = useWords(JOURNAL);
  const [busy, setBusy] = useState(false);
  const { a, b, explanation, note, memory_id, language } = connection;

  async function dismiss() {
    setBusy(true);
    try {
      await send("POST", `/connections/${connection.id}/dismissal`);
      toast("Removed. Mitro will not connect these two passages again.");
      await onDismissed();
    } catch (problem) {
      toast.error(messageOf(problem));
      setBusy(false);
    }
  }

  return (
    <article
      aria-label={`${a.book_title} and ${b.book_title}`}
      className={`${SPREAD} gap-y-8 lg:items-start`}
    >
      <div className="space-y-10">
        <Side side={a} />
        <Side side={b} />
      </div>
      <div>
        <h4 lang={explanation ? lang : undefined} className="font-medium">
          {explanation ? t.why : "Mitro put these together"}
        </h4>
        {explanation && <p className="mt-1 text-pretty">{explanation}</p>}
        {note && (
          <p lang={language} className="mt-4">
            {memory_id ? (
              <Link href={`/memory#${memory_id}`} className="mark tap px-1">
                {note}
              </Link>
            ) : (
              <span className="mark px-1">{note}</span>
            )}
          </p>
        )}
        <Button
          variant="outline"
          className="mt-4"
          lang={lang}
          disabled={busy}
          aria-label={`${t.noFit}: ${a.book_title} and ${b.book_title}`}
          onClick={dismiss}
        >
          {t.noFit}
        </Button>
      </div>
    </article>
  );
}

function Side({ side }: { side: ConnectionSide }) {
  return (
    <figure className="min-w-0">
      <blockquote lang="en" className="font-book text-lead break-words">
        {/^["“]/.test(side.quote) ? side.quote : `“${side.quote}”`}
      </blockquote>
      <figcaption className="text-small mt-3">
        <h4 lang={languageOf(side.book_title)} className="inline break-words">
          {side.book_title}
        </h4>
        ,{" "}
        <Link
          href={placeIn(side.book_id, side.seq)}
          aria-label={`Open this passage in ${side.book_title}, ${side.chapter_title}`}
          className="link tap"
        >
          {side.chapter_title}
        </Link>
      </figcaption>
    </figure>
  );
}
