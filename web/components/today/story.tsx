"use client";

import Link from "next/link";
import { useState } from "react";

import { LoadingIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { messageOf, send } from "@/lib/api";
import { inMarks, placeIn } from "@/lib/today";
import type { Recap } from "@/lib/types";

/** The story up to the reader's page, one short text for each chapter. Only a press asks for it. */
export function StorySoFar({ bookId }: { bookId: string }) {
  const [recap, setRecap] = useState<Recap | null>(null);
  const [writing, setWriting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function tell() {
    setWriting(true);
    setProblem(null);
    try {
      setRecap(await send<Recap>("POST", "/companion/recap", { body: { book_id: bookId } }));
    } catch (error) {
      setProblem(messageOf(error));
    }
    setWriting(false);
  }

  return (
    <section aria-labelledby="story" className="border-rule border-t pt-7">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 id="story" className="display text-title">
            The story so far
          </h3>
          <p className="text-soft mt-1 text-pretty">Recap each chapter up to your saved place.</p>
        </div>
        {(!recap || recap.more) && (
          <Button
            variant="outline"
            className="justify-self-start"
            disabled={writing}
            onClick={() => void tell()}
          >
            {writing && <LoadingIcon />}
            {writing
              ? "Writing the story…"
              : recap
                ? "Write the missing chapters"
                : "Tell me the story"}
          </Button>
        )}
      </div>
      <div aria-live="polite">{recap && <Chapters recap={recap} />}</div>
      {problem && (
        <p role="alert" className="text-brick mt-3">
          {problem}
        </p>
      )}
    </section>
  );
}

/** Under each chapter stand the lines of the book that prove it. */
export function Chapters({ recap }: { recap: Recap }) {
  return (
    <>
      <ol className="mt-6 space-y-8">
        {recap.chapters.map(({ chapter, title, text, quotes }) => (
          <li key={chapter} className="space-y-2">
            <div>
              <p lang="en" className="text-soft text-small">
                {title}
              </p>
              <p lang={recap.language} className="font-book text-voice text-lead mt-1 text-pretty">
                {text}
              </p>
            </div>
            <div className="text-soft text-small">
              <ul aria-label="From the book" className="space-y-1">
                {quotes.map(({ seq, quote }) => (
                  <li key={`${seq}${quote}`}>
                    <Link href={placeIn(recap.book_id, seq)} lang="en" className="font-book link">
                      {inMarks(quote)}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          </li>
        ))}
      </ol>
      <p className="text-soft text-small mt-6">Written by AI. It can be wrong.</p>
    </>
  );
}
