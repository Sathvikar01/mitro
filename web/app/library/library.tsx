"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";

import { ConfirmDelete } from "@/components/confirm-delete";
import { CheckIcon, PlusIcon } from "@/components/icons";
import { Jacket } from "@/components/jacket";
import { keepPath } from "@/components/keep-guest";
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
import { ActionItem, ActionMenu } from "@/components/ui/menu";
import { FilterRow } from "@/components/ui/tab-row";
import { useAccount } from "@/lib/account";
import { SearchField } from "@/components/search-field";
import { searchable } from "@/lib/search";
import { messageOf, send } from "@/lib/api";
import { besideOf, focusOn } from "@/lib/focus";
import { languageOf } from "@/lib/languages";
import { percentRead } from "@/lib/text";
import type { Book } from "@/lib/types";
import { getWithPlace } from "@/lib/unsaved";
import { fill, useWords } from "@/lib/words";
import { NAV } from "@/lib/words/nav";
import { LIBRARY, SHARED } from "@/lib/words/pages";

import { ImportBook } from "./import-book";

const SHELVES = ["all", "reading", "fresh", "finished"] as const;
type Shelf = (typeof SHELVES)[number];

const shelfOf = (book: Book): Shelf =>
  book.completed_at ? "finished" : book.last_read_at ? "reading" : "fresh";

export function Library() {
  const { t, lang } = useWords(LIBRARY);
  const { t: shared } = useWords(SHARED);
  const { t: nav } = useWords(NAV);
  const account = useAccount();
  const guest = account.status === "in" && account.guest;
  const [asking, setAsking] = useState(false);
  const {
    data: books,
    error,
    mutate,
  } = useSWR<Book[]>("/books", getWithPlace, {
    dedupingInterval: 0, // A short visit to a book already changes its place.
  });
  const [removing, setRemoving] = useState<Book | null>(null);
  const [shelf, setShelf] = useState<Shelf>("all");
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
    name === "all" ? matches : matches.filter((book) => shelfOf(book) === name);
  const visible = onShelf(shelf);

  return (
    <div lang={lang}>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="display text-page">{nav.library}</h1>
        {/* A guest learns it now, and not after an upload. */}
        <Button onClick={() => (guest ? setAsking(true) : file.current?.click())} className="px-4">
          <PlusIcon />
          {t.add}
        </Button>
      </div>
      {books.length > 0 && (
        <div className="mt-6 flex flex-col gap-3 md:mt-8 md:flex-row-reverse md:items-center md:justify-between md:gap-8">
          <SearchField ref={search} label={t.search} value={query} onChange={setQuery} />
          <FilterRow
            label={t.status}
            value={shelf}
            options={SHELVES.map(
              (name) =>
                [
                  name,
                  <>
                    {t[name]}
                    <span aria-hidden className="text-soft hidden text-sm tabular-nums lg:inline">
                      {onShelf(name).length}
                    </span>
                  </>,
                ] as const,
            )}
            onChange={setShelf}
            className="min-w-0"
          />
        </div>
      )}
      <p role="status" lang="en" className="sr-only">
        {visible.length} {visible.length === 1 ? "book" : "books"}
      </p>
      {visible.length === 0 && books.length > 0 && (
        <div className="py-12 text-center">
          <h2 className="display text-title">
            {needle ? t.noMatch : fill(t.emptyShelf, { shelf: t[shelf] })}
          </h2>
          <Button
            variant="outline"
            className="mt-5"
            onClick={() => {
              setQuery("");
              setShelf("all");
              search.current?.focus();
            }}
          >
            {t.showAll}
          </Button>
        </div>
      )}
      <ul
        aria-label={nav.library}
        className="mt-7 grid grid-cols-2 gap-x-6 gap-y-10 sm:grid-cols-3 sm:gap-x-10 md:mt-9 lg:grid-cols-4 lg:gap-x-12"
      >
        {visible.map((book) => (
          <OnShelf key={book.id} book={book} onDelete={() => setRemoving(book)} />
        ))}
      </ul>
      <div className="mt-12">
        <ImportBook onImported={() => mutate()} fileRef={file} compact={books.length > 0} />
      </div>

      <ConfirmDelete
        open={removing !== null}
        lang={lang}
        title={fill(t.deleteAsk, { title: removing?.title ?? "" })}
        keep={t.keepBook}
        action={t.deleteBook}
        onClose={() => setRemoving(null)}
        onDelete={() => removing && void remove(removing)}
      >
        {t.deleteHelp}
      </ConfirmDelete>
      <Dialog open={asking} onOpenChange={setAsking}>
        <DialogContent lang={lang}>
          <DialogHeader>
            <DialogTitle>{t.own}</DialogTitle>
            <DialogDescription>{t.needAccount}</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose render={<Button variant="outline" />}>{shared.close}</DialogClose>
            <Link href={keepPath("/library")} className={buttonVariants()}>
              {shared.createAccount}
            </Link>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

/** Under each cover the same things stand at the same height: the name, the line, the state. */
function OnShelf({ book, onDelete }: { book: Book; onDelete: () => void }) {
  const { t, lang } = useWords(LIBRARY);
  const { t: shared } = useWords(SHARED);
  const router = useRouter();
  const finished = book.completed_at !== null;
  const reading = !finished && book.last_read_at !== null;
  const action = finished ? "Read again from the start" : reading ? "Continue" : "Start";
  const percent = percentRead(book.furthest_seq, book.passage_count);
  const back = finished && (book.current_seq ?? 1) > 1;
  return (
    <li id={book.id} className="relative flex flex-col">
      <Link
        href={`/read/${book.id}${finished ? "?from=start" : ""}`}
        aria-label={`${action}: ${book.title}`}
        aria-describedby={`progress-${book.id}`}
        className="opens group flex flex-1 flex-col rounded-sm"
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
        <span aria-hidden className={`mt-auto block pt-3 ${reading ? "" : "invisible"}`}>
          <span className="bg-rule block h-1 overflow-hidden rounded-full">
            <span
              className="bg-voice block h-full min-w-1 rounded-full"
              style={{ width: `${percent}%` }}
            />
          </span>
        </span>
        <span
          id={`progress-${book.id}`}
          className={`text-voice flex h-11 items-center gap-1 text-sm font-medium ${book.imported || back ? "pr-11" : ""}`}
        >
          {finished ? (
            <>
              <CheckIcon /> <span className="truncate">{t.finished}</span>
            </>
          ) : reading ? (
            <span className="truncate">
              {book.current_chapter ? (
                <>
                  <span className="max-sm:hidden">
                    {fill(shared.chapterRead, { now: book.current_chapter, percent })}
                  </span>
                  <span className="sm:hidden">{fill(shared.percentRead, { percent })}</span>
                </>
              ) : (
                fill(shared.percentRead, { percent })
              )}
              {book.current_chapter_title && (
                <span className="sr-only">, {book.current_chapter_title}</span>
              )}
            </span>
          ) : (
            <span className="truncate">{shared.start}</span>
          )}
        </span>
      </Link>
      {(book.imported || back) && (
        <ActionMenu
          label={fill(shared.actions, { name: book.title })}
          className="absolute -right-2.5 bottom-0"
        >
          {back && (
            <ActionItem
              lang={lang}
              className="max-w-72 py-2"
              onClick={() => router.push(`/read/${book.id}`)}
            >
              {fill(t.goBack, { chapter: book.current_chapter_title ?? "" })}
            </ActionItem>
          )}
          {book.imported && (
            <ActionItem lang={lang} danger onClick={onDelete}>
              {t.deleteBook}
            </ActionItem>
          )}
        </ActionMenu>
      )}
    </li>
  );
}
