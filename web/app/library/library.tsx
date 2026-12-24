"use client";

import { Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";

import { Loading, Problem } from "@/components/loading";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { messageOf, send } from "@/lib/api";
import { percentRead } from "@/lib/text";
import type { Book, Chapter } from "@/lib/types";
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

  const reading = books.filter((b) => b.last_read_at && !b.completed_at);
  const completed = books.filter((b) => b.completed_at);
  const waiting = books.filter((b) => !b.last_read_at && !b.completed_at);

  async function remove(book: Book) {
    setRemoving(null);
    try {
      await send("DELETE", `/books/${book.id}`);
      await mutate();
      toast(`Deleted ${book.title}`);
    } catch (problem) {
      toast.error(messageOf(problem));
    }
  }

  const list = (title: string, items: Book[]) =>
    items.length > 0 && (
      <section className="mt-14">
        <h2 className="text-ink-soft text-lg">{title}</h2>
        <ul>
          {items.map((book) => (
            <BookRow key={book.id} book={book} onRemove={() => setRemoving(book)} />
          ))}
        </ul>
      </section>
    );

  return (
    <>
      <h1 className="sr-only">Library</h1>
      {reading[0] ? (
        <ContinueReading book={reading[0]} onRemove={() => setRemoving(reading[0])} />
      ) : (
        <p className="font-book max-w-[24ch] text-4xl leading-tight">
          Pick a book. Serene keeps your place from the first page.
        </p>
      )}
      {list("Also reading", reading.slice(1))}
      {list("Not started", waiting)}
      {list("Completed", completed)}
      <ImportBook onImported={() => mutate()} />

      <Dialog open={removing !== null} onOpenChange={(open) => !open && setRemoving(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete {removing?.title}?</DialogTitle>
            <DialogDescription>
              This also deletes your place, highlights, notes and questions for this book. You
              cannot undo it.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose render={<Button variant="outline" />}>Keep book</DialogClose>
            <Button variant="destructive" onClick={() => removing && remove(removing)}>
              Delete book
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

function ContinueReading({ book, onRemove }: { book: Book; onRemove: () => void }) {
  const { data: chapter } = useSWR<Chapter>(`/books/${book.id}/chapters/${book.current_chapter}`);
  const stopped = chapter?.passages.find((p) => p.id === book.current_passage_id);
  const line = stopped?.kind === "heading" ? chapter?.passages[1] : stopped;
  return (
    <section className="bg-page rounded-lg px-6 py-8 sm:px-12 sm:py-10">
      <h2 className="font-book text-3xl leading-tight">{book.title}</h2>
      <p className="text-ink-soft mt-1">
        You stopped in {book.current_chapter_title}, chapter {book.current_chapter} of{" "}
        {book.chapter_count}.
      </p>
      <p className="book-text mt-5 line-clamp-3 min-h-[5em] max-w-[34rem] text-[1.1875rem]">
        {line?.content}
      </p>
      <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3">
        <Link
          href={`/read/${book.id}`}
          className={buttonVariants({ size: "lg", className: "h-11 px-5 text-base" })}
        >
          Continue reading
        </Link>
        <Progress book={book} />
        {book.imported && <RemoveButton book={book} onRemove={onRemove} />}
      </div>
    </section>
  );
}

function RemoveButton({ book, onRemove }: { book: Book; onRemove: () => void }) {
  return (
    <Button
      variant="ghost"
      size="icon-lg"
      aria-label={`Delete ${book.title}`}
      className="text-ink-soft"
      onClick={onRemove}
    >
      <Trash2 />
    </Button>
  );
}

function Progress({ book }: { book: Book }) {
  const percent = percentRead(book.furthest_seq, book.passage_count);
  return (
    <span className="flex items-center gap-3">
      <span
        role="progressbar"
        aria-label={`Read in ${book.title}`}
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        className="bg-muted h-1.5 w-28 overflow-hidden rounded-full"
      >
        <span className="bg-haldi block h-full" style={{ width: `${percent}%` }} />
      </span>
      <span className="text-ink-soft tabular-nums">{percent}% read</span>
    </span>
  );
}

function BookRow({ book, onRemove }: { book: Book; onRemove: () => void }) {
  const about = [book.author, `${book.chapter_count} chapters`].filter(Boolean).join(", ");
  return (
    <li className="group flex items-start gap-4 py-4">
      <div className="min-w-0 flex-1">
        <Link
          href={`/read/${book.id}`}
          className="font-book hover:text-peacock text-2xl leading-snug"
        >
          {book.title}
        </Link>
        <p className="text-ink-soft">{about}</p>
        {book.last_read_at && !book.completed_at && (
          <div className="mt-2">
            <Progress book={book} />
          </div>
        )}
      </div>
      {book.imported && <RemoveButton book={book} onRemove={onRemove} />}
      <Link
        href={`/read/${book.id}`}
        aria-label={`${book.completed_at ? "Read again" : book.last_read_at ? "Continue" : "Start"}: ${book.title}`}
        className={buttonVariants({ variant: "outline", size: "lg", className: "bg-page" })}
      >
        {book.completed_at ? "Read again" : book.last_read_at ? "Continue" : "Start"}
      </Link>
    </li>
  );
}
