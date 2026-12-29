"use client";

import Link from "next/link";
import { type FormEvent, useId, useMemo, useState } from "react";
import useSWR from "swr";

import { Button } from "@/components/ui/button";
import { Choice } from "@/components/ui/choice";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { messageOf, send } from "@/lib/api";
import { bookNames } from "@/lib/books";
import type { Book, ComparedBook, Edition } from "@/lib/types";
import { useWords } from "@/lib/words";
import { READER } from "@/lib/words/reader";

import { AccountLink } from "./account-link";
import { FromMemory } from "./from-memory";
import { needsAccount } from "./limit";

type Props = {
  bookId: string;
  /** The last passage that counts in this book, or null for everything that was read. */
  upTo: number | null;
  /** What the reader has typed already. */
  question: string;
  /** Go to a passage of the open book. */
  onPlace: (seq: number) => void;
};

/** The way to compare with another book. Only a reader with another open book sees it. */
export function CompareBooks(props: Props) {
  const { data: books } = useSWR<(Book & Edition)[]>("/books");
  const { t, lang } = useWords(READER);
  const [open, setOpen] = useState(false);
  // Books with one title have more in the name, also the open book.
  const names = useMemo(() => bookNames(books ?? []), [books]);
  const others = (books ?? [])
    .filter(({ id, furthest_seq }) => id !== props.bookId && furthest_seq)
    .map(({ id }) => [id, names.get(id)!]);
  if (!others.length) return null;
  const { onPlace, ...rest } = props;
  return (
    <>
      <Button
        variant="ghost"
        lang={lang}
        className="mt-3 h-auto min-h-11 w-full py-2 whitespace-normal"
        onClick={() => setOpen(true)}
      >
        {t.compare}
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="w-[min(56rem,calc(100vw-2rem))]">
          <Comparison
            {...rest}
            names={names}
            others={others}
            onPlace={(seq) => {
              setOpen(false);
              onPlace(seq);
            }}
          />
        </DialogContent>
      </Dialog>
    </>
  );
}

function Comparison({
  bookId,
  upTo,
  question,
  names,
  others,
  onPlace,
}: Props & {
  names: Map<string, string>;
  /** The id and the name of each book that the reader can choose. */
  others: string[][];
}) {
  const id = useId();
  const [text, setText] = useState(question);
  const [other, setOther] = useState(others.length === 1 ? others[0][0] : "");
  const [looking, setLooking] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [limited, setLimited] = useState(false);
  const [found, setFound] = useState<{ sides: ComparedBook[]; upTo: number | null } | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setLooking(true);
    setProblem(null);
    setFound(null);
    try {
      const { sides } = await send<{ sides: ComparedBook[] }>(
        "POST",
        `/books/${bookId}/comparison`,
        { body: { question: text.trim(), with_book: other, up_to_seq: upTo } },
      );
      setFound({ sides, upTo });
    } catch (error) {
      setProblem(messageOf(error));
      setLimited(needsAccount(error));
    }
    setLooking(false);
  }
  return (
    <>
      <DialogHeader>
        <DialogTitle>Compare with another book</DialogTitle>
        <DialogDescription>
          Mitro looks for places in both books, and for what you wrote about them. It writes nothing
          itself, and it looks only at pages that you have read.
        </DialogDescription>
      </DialogHeader>
      <form onSubmit={submit} className="grid gap-4">
        <div>
          <Label htmlFor={`${id}-book`} className="mb-2 block">
            The other book
          </Label>
          <Choice
            id={`${id}-book`}
            value={other}
            options={others.length === 1 ? others : [["", "Choose a book"], ...others]}
            onChange={setOther}
          />
        </div>
        <div>
          <Label htmlFor={`${id}-text`}>What do you want to compare?</Label>
          <Textarea
            id={`${id}-text`}
            value={text}
            rows={2}
            maxLength={600}
            placeholder="How does this promise compare with what I wrote about the lamp?"
            onChange={(event) => setText(event.target.value)}
            className="mt-2"
          />
        </div>
        <Button
          type="submit"
          className="sm:justify-self-start"
          disabled={looking || !other || text.trim().length < 2}
        >
          {looking ? "Looking in both books…" : "Compare"}
        </Button>
      </form>
      <div aria-live="polite">
        {problem && <p role="alert">{problem}</p>}
        {problem && limited && <AccountLink />}
        {found && (
          <div className="grid gap-x-10 gap-y-10 sm:grid-cols-2">
            {found.sides.map((side) => {
              const here = side.book_id === bookId;
              return (
                <Side
                  key={side.book_id}
                  side={side}
                  name={names.get(side.book_id) ?? side.book_title}
                  limit={here && found.upTo ? "Only up to here" : "As far as you have read"}
                  onPlace={here ? onPlace : undefined}
                />
              );
            })}
          </div>
        )}
      </div>
      <DialogFooter>
        <DialogClose render={<Button variant="outline" />}>Close</DialogClose>
      </DialogFooter>
    </>
  );
}

/** One book of the two. Its own words and the words of the reader never stand in one list. */
function Side({
  side,
  name,
  limit,
  onPlace,
}: {
  side: ComparedBook;
  name: string;
  limit: string;
  onPlace?: (seq: number) => void;
}) {
  return (
    <section aria-label={name} className="min-w-0">
      <h3 className="display text-xl break-words">{name}</h3>
      <p className="text-soft text-small mt-1">{limit}</p>
      <h4 className="text-soft text-small mt-5">From the book</h4>
      {side.places.length === 0 && (
        <p className="mt-1 text-pretty">
          No place that you have read here shares a word with your question. Try other words.
        </p>
      )}
      <ul className="mt-2 space-y-5">
        {side.places.map((place) => (
          <li key={place.passage_id}>
            <blockquote lang="en" className="font-book text-lg break-words">
              {place.text}
            </blockquote>
            <p className="text-small mt-1">
              {onPlace ? (
                <button type="button" className="link" onClick={() => onPlace(place.seq)}>
                  {place.chapter_title}
                </button>
              ) : (
                <Link href={`/read/${side.book_id}?at=${place.seq}`} className="link">
                  {place.chapter_title}
                </Link>
              )}
            </p>
          </li>
        ))}
      </ul>
      {side.words?.length ? (
        <FromMemory memories={side.words} language="en" title="Your own words" />
      ) : (
        <>
          <h4 className="text-soft text-small mt-6">Your own words</h4>
          <p className="mt-1 text-pretty">
            {side.words
              ? "Mitro found nothing that you wrote about this here."
              : "Memory is off, so what you wrote stays out of this."}
          </p>
        </>
      )}
    </section>
  );
}
