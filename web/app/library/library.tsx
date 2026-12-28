"use client";

import Link from "next/link";
import { type CSSProperties, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";

import { ConfirmDelete } from "@/components/confirm-delete";
import { TrashIcon } from "@/components/icons";
import { Jacket } from "@/components/jacket";
import { Loading, Problem } from "@/components/loading";
import { Button } from "@/components/ui/button";
import { messageOf, send } from "@/lib/api";
import { besideOf, focusOn } from "@/lib/focus";
import { languageOf } from "@/lib/languages";
import { percentRead } from "@/lib/text";
import type { Book } from "@/lib/types";
import { getWithPlace } from "@/lib/unsaved";

import { ImportBook } from "./import-book";

export function Library() {
  const {
    data: books,
    error,
    mutate,
  } = useSWR<Book[]>("/books", getWithPlace, {
    dedupingInterval: 0, // A short visit to a book already changes its place.
  });
  const [removing, setRemoving] = useState<Book | null>(null);
  if (error && !books) return <Problem message={messageOf(error)} onRetry={() => mutate()} />;
  if (!books) return <Loading label="Opening your books" />;

  async function remove(book: Book) {
    setRemoving(null);
    const beside = besideOf(book.id);
    try {
      await send("DELETE", `/books/${book.id}`);
      await mutate();
      toast(`Deleted ${book.title}`);
      focusOn(beside);
    } catch (problem) {
      toast.error(messageOf(problem));
    }
  }

  const shelves = [
    { name: "Reading", books: books.filter((b) => b.last_read_at && !b.completed_at) },
    { name: "Not started", books: books.filter((b) => !b.last_read_at && !b.completed_at) },
    { name: "Finished", books: books.filter((b) => b.completed_at) },
  ].filter((shelf) => shelf.books.length > 0);

  return (
    <>
      {shelves.map((shelf) => (
        <section key={shelf.name} className="mt-14 md:mt-20">
          <h2 className="display text-title">{shelf.name}</h2>
          <ul className="mt-8 grid grid-cols-2 gap-x-6 gap-y-14 sm:grid-cols-3 sm:gap-x-10 lg:grid-cols-4 lg:gap-x-14">
            {shelf.books.map((book, index) => (
              <li
                key={book.id}
                id={book.id}
                className="rise relative"
                style={{ "--i": Math.min(index, 8) } as CSSProperties}
              >
                <OnShelf book={book} />
                {book.imported && (
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Delete ${book.title}`}
                    className="-mt-1 -ml-3"
                    onClick={() => setRemoving(book)}
                  >
                    <TrashIcon />
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}
      <div className="mt-20 md:mt-28">
        <ImportBook onImported={() => mutate()} />
      </div>

      <ConfirmDelete
        open={removing !== null}
        title={`Delete ${removing?.title ?? "the book"}?`}
        keep="Keep book"
        action="Delete book"
        onClose={() => setRemoving(null)}
        onDelete={() => removing && void remove(removing)}
      >
        This also deletes your place, highlights, notes and questions for this book. You cannot undo
        it.
      </ConfirmDelete>
    </>
  );
}

function OnShelf({ book }: { book: Book }) {
  const finished = book.completed_at !== null;
  const action = finished ? "Read again from the start" : book.last_read_at ? "Continue" : "Start";
  const place = finished
    ? "Finished"
    : book.last_read_at
      ? `${percentRead(book.furthest_seq, book.passage_count)}% read, ${book.current_chapter_title}`
      : [book.author, `${book.chapter_count} chapters`].filter(Boolean).join(", ");
  return (
    <>
      <Link
        href={`/read/${book.id}${finished ? "?from=start" : ""}`}
        aria-label={`${action}: ${book.title}`}
        className="opens block rounded-sm"
      >
        <Jacket book={book} />
        <span lang={languageOf(book.title)} className="font-book mt-5 block text-lg leading-snug">
          {book.title}
        </span>
        <span className="text-soft text-small mt-0.5 block">{place}</span>
        {finished && <span className="text-small mt-1 block font-medium">{action}</span>}
      </Link>
      {finished && (book.current_seq ?? 1) > 1 && (
        <Link
          href={`/read/${book.id}`}
          aria-label={`Go back to ${book.current_chapter_title}: ${book.title}`}
          className="link text-small flex min-h-11 items-center"
        >
          Go back to {book.current_chapter_title}
        </Link>
      )}
    </>
  );
}
