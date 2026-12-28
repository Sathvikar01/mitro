"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";

import { ConfirmDelete } from "@/components/confirm-delete";
import { CheckIcon, PlusIcon, TrashIcon } from "@/components/icons";
import { Jacket } from "@/components/jacket";
import { Loading, Problem } from "@/components/loading";
import { Button } from "@/components/ui/button";
import { SearchField } from "@/components/search-field";
import { searchable } from "@/lib/search";
import { messageOf, send } from "@/lib/api";
import { besideOf, focusOn } from "@/lib/focus";
import { languageOf } from "@/lib/languages";
import { percentRead } from "@/lib/text";
import type { Book } from "@/lib/types";
import { getWithPlace } from "@/lib/unsaved";

import { ImportBook } from "./import-book";

const shelves = ["All", "Reading", "Not started", "Finished"] as const;
type Shelf = (typeof shelves)[number];

function shelfOf(book: Book) {
  return book.completed_at ? "Finished" : book.last_read_at ? "Reading" : "Not started";
}

export function Library() {
  const {
    data: books,
    error,
    mutate,
  } = useSWR<Book[]>("/books", getWithPlace, {
    dedupingInterval: 0, // A short visit to a book already changes its place.
  });
  const [removing, setRemoving] = useState<Book | null>(null);
  const [shelf, setShelf] = useState<Shelf>("All");
  const [query, setQuery] = useState("");
  const search = useRef<HTMLInputElement>(null);
  const file = useRef<HTMLInputElement>(null);
  if (error && !books) return <Problem message={messageOf(error)} onRetry={() => mutate()} />;
  if (!books) return <Loading label="Opening your books" form="shelf" />;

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

  const needle = searchable(query.trim());
  const matches = books.filter((book) =>
    searchable(`${book.title} ${book.author ?? ""}`).includes(needle),
  );
  const onShelf = (name: Shelf) =>
    name === "All" ? matches : matches.filter((book) => shelfOf(book) === name);
  const visible = onShelf(shelf);

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="display text-page">Library</h1>
        <Button onClick={() => file.current?.click()} className="px-4">
          <PlusIcon />
          Add book
        </Button>
      </div>
      {books.length > 0 && (
        <div className="mt-6 flex flex-col gap-3 md:mt-8 md:flex-row-reverse md:items-center md:justify-between">
          <SearchField
            ref={search}
            label="Search by title or author"
            value={query}
            onChange={setQuery}
          />
          <div
            role="group"
            aria-label="Reading status"
            className="border-rule flex flex-wrap justify-between border-b sm:justify-start sm:gap-6 md:border-0"
          >
            {shelves.map((name) => (
              <button
                key={name}
                aria-pressed={name === shelf}
                onClick={() => setShelf(name)}
                className="text-soft hover:text-ink aria-pressed:border-teal aria-pressed:text-teal flex h-11 min-w-10 cursor-pointer items-center justify-center gap-2 border-b-2 border-transparent text-sm font-medium transition-colors sm:text-base"
              >
                {name}
                <span aria-hidden className="text-soft hidden text-sm tabular-nums lg:inline">
                  {onShelf(name).length}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
      <p role="status" className="sr-only">
        {visible.length} {visible.length === 1 ? "book" : "books"}
      </p>
      {visible.length === 0 && books.length > 0 && (
        <div className="py-12 text-center">
          <h2 className="display text-title">
            {needle ? "No matching books" : `No books in “${shelf}” yet`}
          </h2>
          <Button
            variant="outline"
            className="mt-5"
            onClick={() => {
              setQuery("");
              setShelf("All");
              search.current?.focus();
            }}
          >
            Show all books
          </Button>
        </div>
      )}
      <ul
        aria-label="Books"
        className="mt-7 grid grid-cols-2 gap-x-6 gap-y-10 sm:grid-cols-3 sm:gap-x-10 md:mt-9 lg:grid-cols-4 lg:gap-x-12"
      >
        {visible.map((book) => (
          <li key={book.id} id={book.id} className="relative">
            <OnShelf book={book} />
            {book.imported && (
              <Button
                variant="ghost"
                size="icon"
                aria-label={`Delete ${book.title}`}
                className="hover:text-brick absolute right-0 bottom-0"
                onClick={() => setRemoving(book)}
              >
                <TrashIcon />
              </Button>
            )}
          </li>
        ))}
      </ul>
      <div className="mt-12">
        <ImportBook onImported={() => mutate()} fileRef={file} compact={books.length > 0} />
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
  const progress = percentRead(book.furthest_seq, book.passage_count);
  return (
    <>
      <Link
        href={`/read/${book.id}${finished ? "?from=start" : ""}`}
        aria-label={`${action}: ${book.title}`}
        aria-describedby={`progress-${book.id}`}
        className="opens group flex h-full flex-col rounded-sm"
      >
        <Jacket book={book} />
        <span
          lang={languageOf(book.title)}
          className="font-book text-lead group-hover:text-voice mt-5 line-clamp-3 leading-snug wrap-anywhere"
        >
          {book.title}
        </span>
        {book.author && (
          <span className="text-soft text-small mt-1 line-clamp-2 wrap-anywhere">
            {book.author}
          </span>
        )}
        <span
          id={`progress-${book.id}`}
          className={`text-voice mt-auto flex min-h-14 flex-col justify-center gap-2 pt-3 text-sm font-medium ${book.imported ? "pr-11" : ""}`}
        >
          {book.completed_at ? (
            <span className="flex items-center gap-1">
              <CheckIcon /> Finished
            </span>
          ) : book.last_read_at ? (
            <>
              <span className="bg-rule h-1 overflow-hidden rounded-full">
                <span
                  className="bg-voice block h-full min-w-1 rounded-full"
                  style={{ width: `${progress}%` }}
                />
              </span>
              <span className="truncate">
                {progress}% read
                {book.current_chapter && (
                  <span className={book.imported ? "max-sm:sr-only" : ""}>
                    , chapter {book.current_chapter}
                  </span>
                )}
                {book.current_chapter_title && (
                  <span className="sr-only">, {book.current_chapter_title}</span>
                )}
              </span>
            </>
          ) : (
            <span>Start reading</span>
          )}
        </span>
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
