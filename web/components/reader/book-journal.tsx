"use client";

import Link from "next/link";
import { useState } from "react";
import useSWR from "swr";

import { Changes } from "@/components/changes";
import { Loading, Problem } from "@/components/loading";
import { Older } from "@/components/older";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { messageOf } from "@/lib/api";
import { languageOf } from "@/lib/languages";
import { type Limit, ownWords } from "@/lib/memory";
import type { Book, Highlight, Memory } from "@/lib/types";
import { useMemories } from "@/lib/use-memories";

import { WishesHere } from "./wishes-here";

type Props = {
  book: Book;
  side: "right" | "bottom";
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** The reader reads without memory now. */
  quiet: boolean;
  onQuiet: (quiet: boolean) => void;
  sessionId: string | null;
  /** Set when the reader went back and wants to know nothing from later in the reading. */
  limit: Limit | null;
  /** Opens a passage of this book. */
  onPassage: (seq: number) => void;
};

/**
 * What Mitro remembers and what the reader noted, beside the open page. The page, the selected words
 * and an open question stay as they are.
 */
export function BookJournal(props: Props) {
  const { book, side, open, onOpenChange, quiet, onQuiet, sessionId, limit, onPassage } = props;
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side={side}>
        <div className="p-6 pr-14 pb-4">
          <SheetTitle>Journal</SheetTitle>
          <SheetDescription className="mt-1">Your place in the book stays.</SheetDescription>
        </div>
        <Session quiet={quiet} onQuiet={onQuiet} />
        {open && !quiet && <WishesHere book={book} sessionId={sessionId} />}
        {open && <Entries book={book} limit={limit} onPassage={onPassage} />}
      </SheetContent>
    </Sheet>
  );
}

/** Each choice starts a new reading session, so a session is with memory or without it. */
function Session({ quiet, onQuiet }: Pick<Props, "quiet" | "onQuiet">) {
  return (
    <section aria-label="Memory in this session" className="bg-wash mx-6 mb-6 rounded-lg p-4">
      <p role="status" className="font-medium">
        {quiet ? "You read without memory" : "Mitro remembers this session"}
      </p>
      <p className="mt-1 text-pretty">
        {quiet
          ? "Answers use the book and none of your earlier words. Mitro does not learn from what you ask, mark or write now, also not later. This holds for this book until you change it or close this tab."
          : "Answers can use what you wrote before, and Mitro can learn from this session."}
      </p>
      <details className="mt-1">
        <summary className="link tap my-2 w-fit cursor-pointer">What stays</summary>
        <ul className="list-disc space-y-1 pb-2 pl-5 text-pretty">
          <li>Your place in the book is saved in both cases.</li>
          <li>
            Without memory, your questions and notes still stay in History. Delete them there.
          </li>
          <li>What Mitro remembers already does not change.</li>
          <li>The research choice in Settings is something else. It does not change either.</li>
        </ul>
      </details>
      <Button variant="outline" className="mt-2" onClick={() => onQuiet(!quiet)}>
        {quiet ? "Read with memory again" : "Read without memory"}
      </Button>
    </section>
  );
}

function Entries({ book, limit, onPassage }: Pick<Props, "book" | "limit" | "onPassage">) {
  const [every, setEvery] = useState(false);
  const pages = useMemories({ part: "pages", book_id: every ? "" : book.id, ...limit });
  const marks = useSWR<Highlight[]>(every ? null : `/books/${book.id}/highlights`);
  const last = limit ? Number(limit.up_to_seq) : Infinity;
  const notes = marks.data?.filter((mark) => mark.note && mark.seq! <= last) ?? [];
  const error = pages.error ?? marks.error;
  const ready = pages.memories && (every || marks.data);
  return (
    <div className="px-6 pb-8">
      <div role="group" aria-label="Pages about" className="flex gap-2">
        {[false, true].map((all) => (
          <Button
            key={String(all)}
            variant={every === all ? "default" : "outline"}
            aria-pressed={every === all}
            onClick={() => setEvery(all)}
          >
            {all ? "Every book" : "This book"}
          </Button>
        ))}
      </div>
      {!ready &&
        (error ? (
          <Problem
            message={messageOf(error)}
            onRetry={() => void Promise.all([pages.refresh(), marks.mutate()])}
          />
        ) : (
          <Loading label="Opening your journal" />
        ))}
      {limit && (
        <p className="text-soft text-small mt-6 text-pretty">
          You read only up to here, so pages and notes from later in the book are not shown.
        </p>
      )}
      {ready && !limit && !pages.memories!.length && !notes.length && (
        <p className="mt-6 text-pretty">
          Nothing is here yet. Ask a question, write a note or save a reflection. Mitro looks at
          your words when you leave the book.
        </p>
      )}
      {ready && pages.memories!.length > 0 && (
        <section className="mt-8">
          <h3 className="display text-xl">What Mitro remembers</h3>
          <p className="text-soft text-small mt-1">
            Your words, and what Mitro understood. Mitro can be wrong.
          </p>
          <ul className="mt-5 space-y-6">
            {pages.memories!.map((memory) => (
              <Remembered
                key={memory.id}
                memory={memory}
                book={book}
                limit={limit}
                onPassage={onPassage}
              />
            ))}
          </ul>
          <Older older={pages.older} label="Show older pages" />
        </section>
      )}
      {ready && notes.length > 0 && (
        <section className="mt-10">
          <h3 className="display text-xl">Your notes</h3>
          <p className="text-soft text-small mt-1">You wrote these beside the text.</p>
          <ul className="mt-5 space-y-6">
            {notes.map((note) => (
              <li key={note.id}>
                <p lang={languageOf(note.note!)} className="break-words">
                  {note.note}
                </p>
                <p lang="en" className="font-book mt-1">
                  <mark className="mark">{note.quote}</mark>
                </p>
                <Place onOpen={() => onPassage(note.seq!)}>{note.chapter_title!}</Place>
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className="mt-10">
        <Link href={every ? "/memory" : `/memory?book=${book.id}`} className="link">
          Correct or delete in the journal
        </Link>
      </p>
    </div>
  );
}

function Remembered({
  memory,
  book,
  limit,
  onPassage,
}: {
  memory: Memory;
  book: Book;
  limit: Limit | null;
  onPassage: (seq: number) => void;
}) {
  const [open, setOpen] = useState(false);
  const said = ownWords(memory);
  const at = memory.evidence.findLast((event) => event.seq !== null);
  const here = at?.book_id === book.id;
  return (
    <li>
      <p lang={languageOf(said)} className="font-book text-lg break-words">
        {said}
      </p>
      {memory.saved && <p className="text-soft text-small mt-1">You saved these words yourself.</p>}
      {said !== memory.text && (
        <p lang="en" className="text-soft text-small mt-1">
          Mitro understood: {memory.text}
        </p>
      )}
      {at && here && <Place onOpen={() => onPassage(at.seq!)}>{at.chapter_title!}</Place>}
      {at && !here && (
        <Link
          href={`/read/${at.book_id}?at=${at.seq}`}
          className="link tap text-small mt-2 inline-block"
        >
          {[at.book_title, at.chapter_title].filter(Boolean).join(", ")}
        </Link>
      )}
      {memory.supersedes_id && (
        <details className="mt-2" onToggle={(event) => setOpen(event.currentTarget.open)}>
          <summary className="link tap text-small w-fit cursor-pointer">How this changed</summary>
          <div className="mt-3">{open && <Changes memory={memory} limit={limit} />}</div>
        </details>
      )}
    </li>
  );
}

function Place({ onOpen, children }: { onOpen: () => void; children: string }) {
  return (
    <button type="button" className="link tap text-small mt-2 text-left" onClick={onOpen}>
      {children}
    </button>
  );
}
