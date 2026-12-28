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
    <section aria-labelledby="story" className="pt-20 lg:pt-28">
      <h3 id="story" className="display text-title">
        The story so far
      </h3>
      <p className="text-soft mt-3 max-w-[56ch] text-pretty">
        A short text for each chapter that you have read. It stops at your page.
      </p>
      <div aria-live="polite">{recap && <Chapters recap={recap} />}</div>
      {(!recap || recap.more) && (
        <Button variant="outline" className="mt-6" disabled={writing} onClick={() => void tell()}>
          {writing && <LoadingIcon />}
          {writing
            ? "Writing the story…"
            : recap
              ? "Write the missing chapters"
              : "Tell me the story"}
        </Button>
      )}
      {problem && (
        <p role="alert" className="text-brick mt-3">
          {problem}
        </p>
      )}
    </section>
  );
}

/** Each chapter stands beside the lines of the book that prove it. */
export function Chapters({ recap }: { recap: Recap }) {
  return (
    <>
      <ol className="mt-8 space-y-8">
        {recap.chapters.map(({ chapter, title, text, quotes }) => (
          <li
            key={chapter}
            className="grid gap-x-16 gap-y-1.5 lg:grid-cols-[minmax(0,40rem)_minmax(0,1fr)]"
          >
            <div>
              <p lang="en" className="text-soft text-small">
                {title}
              </p>
              <p
                lang={recap.language}
                className="font-book text-voice mt-1 text-xl leading-relaxed text-pretty"
              >
                {text}
              </p>
            </div>
            <div className="text-soft text-small lg:pt-7">
              From the book:
              <ul>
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
