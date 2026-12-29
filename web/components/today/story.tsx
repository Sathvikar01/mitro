"use client";

import Link from "next/link";
import { useState } from "react";

import { DownIcon, LoadingIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Refusal } from "@/components/ui/refusal";
import { send } from "@/lib/api";
import { briefingWords } from "@/lib/briefing-words";
import { inMarks, placeIn } from "@/lib/today";
import type { Recap } from "@/lib/types";
import { useWords } from "@/lib/words";
import { TODAY } from "@/lib/words/pages";

/**
 * The story up to the reader's page, one short text for each chapter. It is one row until a press
 * opens it, and only the first press asks for the story.
 */
export function StorySoFar({ bookId }: { bookId: string }) {
  const { t, lang } = useWords(TODAY);
  const [open, setOpen] = useState(false);
  const [recap, setRecap] = useState<Recap | null>(null);
  const [writing, setWriting] = useState(false);
  const [problem, setProblem] = useState<unknown>(null);

  async function tell() {
    setWriting(true);
    setProblem(null);
    try {
      setRecap(await send<Recap>("POST", "/companion/recap", { body: { book_id: bookId } }));
    } catch (error) {
      setProblem(error);
    }
    setWriting(false);
  }

  return (
    <section lang={lang} aria-labelledby="story">
      <h2 id="story">
        <button
          type="button"
          aria-expanded={open}
          className="hover:text-voice flex min-h-12 w-full items-center justify-between gap-4 text-left font-medium transition-colors"
          onClick={() => {
            setOpen(!open);
            if (!open && !recap && !writing) void tell();
          }}
        >
          {t.story}
          <DownIcon
            className={`text-soft size-5 shrink-0 transition-transform ${open ? "rotate-180" : ""}`}
          />
        </button>
      </h2>
      <div hidden={!open} className="pb-5">
        <div aria-live="polite">
          {recap && <Chapters recap={recap} />}
          {writing && (
            <p className="text-soft mt-2 flex items-center gap-2">
              <LoadingIcon /> {t.storyWriting}
            </p>
          )}
        </div>
        <Refusal error={problem} className="mt-2" />
        {!writing && (recap?.more || problem !== null) && (
          <Button variant="outline" className="mt-4" onClick={() => void tell()}>
            {recap ? t.storyMore : briefingWords(lang).again}
          </Button>
        )}
      </div>
    </section>
  );
}

/** Under each chapter stand the lines of the book that prove it. */
export function Chapters({ recap }: { recap: Recap }) {
  const words = briefingWords(recap.language);
  return (
    <>
      <ol className="mt-2 space-y-6">
        {recap.chapters.map(({ chapter, title, text, quotes }) => (
          <li key={chapter} className="space-y-2">
            <div>
              <h3 lang="en" className="text-soft text-small">
                {title}
              </h3>
              <p lang={recap.language} className="font-book text-voice text-lead mt-1 text-pretty">
                {text}
              </p>
            </div>
            <ul
              lang={recap.language}
              aria-label={words.book}
              className="text-soft space-y-1 leading-6"
            >
              {quotes.map(({ seq, quote }) => (
                <li key={`${seq}${quote}`}>
                  <Link href={placeIn(recap.book_id, seq)} lang="en" className="font-book link">
                    {inMarks(quote)}
                  </Link>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
      <p lang={recap.language} className="text-soft mt-5 text-sm">
        {words.byAi}
      </p>
    </>
  );
}
