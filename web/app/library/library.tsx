"use client";

import { Trash2 } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useState } from "react";
import { toast } from "sonner";
import useSWR, { useSWRConfig } from "swr";

import { Loading, Problem } from "@/components/loading";
import { BriefingView } from "@/components/today/briefing";
import { ReplyToBriefing } from "@/components/today/reply";
import { useFreshConnections } from "@/components/today/use-fresh-connections";
import { Week } from "@/components/today/week";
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
import { ApiError, messageOf, send } from "@/lib/api";
import { percentRead } from "@/lib/text";
import { planText, todayPath } from "@/lib/today";
import type { Book, Briefing, Chapter, Profile, Today } from "@/lib/types";
import { getWithPlace } from "@/lib/unsaved";

import { ImportBook } from "./import-book";
import { Welcome } from "./welcome";

export function Library() {
  const {
    data: books,
    error,
    mutate,
  } = useSWR<Book[]>("/books", getWithPlace, {
    dedupingInterval: 0, // A short visit to a book already changes its place.
  });
  const [removing, setRemoving] = useState<Book | null>(null);
  const [chosen, setChosen] = useState<string | null>(null);
  if (error && !books) return <Problem message={messageOf(error)} onRetry={() => mutate()} />;
  if (!books) return <Loading label="Opening your books" />;

  const reading = books.filter((b) => b.last_read_at && !b.completed_at);
  const completed = books.filter((b) => b.completed_at);
  const open = reading.find((b) => b.id === chosen) ?? reading[0];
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

  function choose(book: Book) {
    setChosen(book.id);
    window.scrollTo({ top: 0, behavior: "instant" });
    focusOn("open-book");
  }

  const list = (title: string, items: Book[], onChoose?: (book: Book) => void) =>
    items.length > 0 && (
      <section className="mt-14">
        <h2 className="text-ink-soft text-lg">{title}</h2>
        <ul>
          {items.map((book) => (
            <BookRow
              key={book.id}
              book={book}
              onRemove={() => setRemoving(book)}
              onChoose={onChoose && (() => onChoose(book))}
            />
          ))}
        </ul>
      </section>
    );

  return (
    <>
      <h1 className="sr-only">Library</h1>
      {reading.length + completed.length > 0 ? (
        <>
          <TodayView
            books={books}
            open={open}
            chosen={open !== reading[0]}
            onRemove={() => open && setRemoving(open)}
          />
          {list(
            "Also reading",
            reading.filter((b) => b !== open),
            choose,
          )}
          {list("Not started", waiting)}
          {list("Completed", completed)}
        </>
      ) : (
        <Welcome>{list("Pick a book to start", waiting)}</Welcome>
      )}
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

/** The button that the reader pressed goes away, so the focus goes to what came for it. */
const focusOn = (id: string) =>
  requestAnimationFrame(() => document.getElementById(id)?.focus({ preventScroll: true }));

/** The open book first. The briefing and the week join it when they are ready. */
function TodayView({
  books,
  open,
  chosen,
  onRemove,
}: {
  books: Book[];
  open: Book | undefined;
  chosen: boolean;
  onRemove: () => void;
}) {
  const path = todayPath(chosen ? open?.id : undefined);
  const { mutate: mutateAny } = useSWRConfig();
  const {
    data: today,
    error,
    mutate,
  } = useSWR<Today>(path, getWithPlace, {
    dedupingInterval: 0,
    keepPreviousData: true, // The week stays on the page when another book comes to the top.
    shouldRetryOnError: false,
  });
  const { data: me } = useSWR<Profile>("/me");
  // Counts what the reader changed here, so that the same place gets a new briefing.
  const [changes, setChanges] = useState(0);
  const mine = today?.book && today.book.id === open?.id ? today : null;
  const wanted = mine && !mine.briefing && !mine.hidden ? open : null;
  const writing = useSWR(
    wanted ? ["/companion/briefing", wanted.id, wanted.current_seq, changes] : null,
    ([path, book_id]) => send<Briefing>("POST", path as string, { body: { book_id } }),
    {
      revalidateOnReconnect: false,
      shouldRetryOnError: false,
      onSuccess: (briefing) =>
        void mutate((now) => now && { ...now, briefing }, { revalidate: false }),
    },
  );
  const settled = (today && !writing.isValidating) || error;
  useFreshConnections(settled ? books : undefined, () => void mutate());

  const briefing = mine && !mine.hidden ? mine.briefing : null;
  const plan = mine?.plan;
  const changed = () => {
    setChanges((count) => count + 1);
    void mutate();
  };

  // For the book of this moment: the reader can choose another one before the reply comes.
  const change = (part: Partial<Today>) =>
    mutateAny<Today>(path, (now) => now && { ...now, ...part }, { revalidate: false });

  async function hide(hidden: boolean) {
    try {
      await send("PUT", "/companion/briefing/hidden", { body: { book_id: open!.id, hidden } });
      await change({ hidden });
    } catch (problem) {
      toast.error(messageOf(problem));
    }
  }

  async function addStory() {
    const briefing = await send<Briefing>("POST", "/companion/briefing", {
      body: { book_id: open!.id, story: true },
    });
    await change({ briefing });
    focusOn("briefing");
    return briefing;
  }

  const nothingToSay = writing.error instanceof ApiError && writing.error.status === 409;
  const problem = error ?? (wanted && !nothingToSay ? writing.error : null);
  return (
    <>
      {open ? (
        <ContinueReading book={open} onRemove={onRemove}>
          {plan && (
            <p className="mt-4">
              <span className="mark cursor-auto px-1">Today’s plan: {planText(plan)}</span>
            </p>
          )}
          {briefing && (
            <BriefingView
              key={briefing.id}
              briefing={briefing}
              onHide={() => void hide(true)}
              onStory={addStory}
              onChanged={changed}
            />
          )}
          {mine?.hidden && (
            <p className="border-rule text-ink-soft mt-8 border-t pt-6">
              Your briefing is hidden for today.{" "}
              <button
                type="button"
                className="text-peacock min-h-11 underline underline-offset-4"
                onClick={() => void hide(false)}
              >
                Show it again
              </button>
            </p>
          )}
          <div role="status">
            {writing.isValidating && !briefing && (
              <p className="border-rule text-peacock mt-8 border-t pt-6">
                Mitro prepares your briefing. You can start reading now.
              </p>
            )}
          </div>
          {problem && !writing.isValidating && (
            <p className="border-rule text-ink-soft mt-8 border-t pt-6">
              There is no briefing now. {messageOf(problem)}{" "}
              <button
                type="button"
                className="text-peacock underline underline-offset-4"
                onClick={() => void (error ? mutate() : writing.mutate())}
              >
                Try again
              </button>
            </p>
          )}
          {today && (
            <ReplyToBriefing
              key={open.id}
              bookId={open.id}
              language={me?.answer_language}
              onPlan={changed}
            />
          )}
        </ContinueReading>
      ) : (
        <p className="font-book max-w-[24ch] text-4xl leading-tight">
          Pick your next book. Mitro keeps your place from the first page.
        </p>
      )}
      {today && <Week week={today.week} />}
      {today && today.connections.length > 0 && (
        <p className="text-ink-soft mt-10">
          An experiment:{" "}
          <Link href="/connections" className="text-peacock underline underline-offset-4">
            two passages from your books, side by side
          </Link>
        </p>
      )}
    </>
  );
}

function ContinueReading({
  book,
  onRemove,
  children,
}: {
  book: Book;
  onRemove: () => void;
  children?: ReactNode;
}) {
  const { data: chapter } = useSWR<Chapter>(`/books/${book.id}/chapters/${book.current_chapter}`);
  const stopped = chapter?.passages.find((p) => p.id === book.current_passage_id);
  const line = stopped?.kind === "heading" ? chapter?.passages[1] : stopped;
  return (
    <section className="bg-page rounded-lg px-6 py-8 sm:px-12 sm:py-10">
      <h2 id="open-book" tabIndex={-1} className="font-book text-3xl leading-tight outline-none">
        {book.title}
      </h2>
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
      {children}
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

function BookRow({
  book,
  onRemove,
  onChoose,
}: {
  book: Book;
  onRemove: () => void;
  onChoose?: () => void;
}) {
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
          <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1">
            <Progress book={book} />
            {onChoose && (
              <button
                type="button"
                aria-label={`Briefing for ${book.title}`}
                className="text-peacock min-h-11 underline underline-offset-4"
                onClick={onChoose}
              >
                Briefing
              </button>
            )}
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
