"use client";

import { useDeferredValue, useRef, useState } from "react";
import useSWR from "swr";

import { CheckIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { messageOf } from "@/lib/api";
import type { BookWithChapters, ChapterRef } from "@/lib/types";

type Found = {
  up_to_seq: number;
  results: { passage_id: string; seq: number; chapter_title: string; excerpt: string }[];
};

const MOST_FOUND = 50; // The server gives at most this many.
export function SearchIcon() {
  return (
    <svg
      aria-hidden
      className="size-5 shrink-0"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      strokeLinecap="round"
    >
      <circle cx="10.5" cy="10.5" r="6.75" />
      <path d="M15.5 15.5 21 21" />
    </svg>
  );
}

export function Contents({
  book,
  current,
  furthest,
  mode,
  onClose,
  onChapter,
  onPassage,
}: {
  book: BookWithChapters;
  current: number;
  furthest: number;
  mode: "chapters" | "search" | null;
  onClose: () => void;
  onChapter: (chapter: ChapterRef) => void;
  onPassage: (seq: number) => void;
}) {
  const [words, setWords] = useState("");
  const search = useRef<HTMLInputElement>(null);
  const here = useRef<HTMLButtonElement>(null);
  const query = useDeferredValue(words.trim());
  const searching = mode !== null && query.length > 1;
  // The results of other words are never here: each search has its own data and its own error.
  const { data, error, isValidating, mutate } = useSWR<Found>(
    searching ? `/books/${book.id}/search?q=${encodeURIComponent(query)}` : null,
  );
  const found = error ? undefined : data;
  const count = found?.results.length ?? 0;
  const state = !searching
    ? ""
    : found
      ? count === 0
        ? "Not found in the part you read. The search does not look further ahead."
        : `${count === MOST_FOUND ? `The first ${count}` : count} ${count === 1 ? "place" : "places"} in the part you read`
      : error && !isValidating
        ? `The search did not work. ${messageOf(error)}`
        : "Searching…";
  return (
    <Sheet
      open={!!mode}
      onOpenChange={(open) => !open && onClose()}
      onOpenChangeComplete={(open) => !open && setWords("")}
    >
      <SheetContent side="left" initialFocus={mode === "search" ? search : here}>
        <div className="px-6 pt-6 pr-14 pb-4">
          <SheetTitle>{book.title}</SheetTitle>
          <SheetDescription className="mt-1">
            {[book.author, book.edition_label].filter(Boolean).join(", ")}
          </SheetDescription>
        </div>
        <div className="border-rule relative mx-5 border-b pb-5">
          <span className="text-soft pointer-events-none absolute top-3.5 left-3">
            <SearchIcon />
          </span>
          <Input
            ref={search}
            type="search"
            value={words}
            aria-label="Find words in the part you read"
            placeholder="Find in pages read"
            className="pl-10"
            onChange={(event) => setWords(event.target.value)}
          />
        </div>
        {/* Always on the page, so that a screen reader hears each change. */}
        <p role="status" className={`text-soft px-6 ${state ? "pb-3" : ""}`}>
          {state}
        </p>
        {searching && error && !found && (
          <Button
            variant="outline"
            className="mx-6 mb-4"
            disabled={isValidating}
            onClick={() => {
              search.current?.focus(); // This button goes away. The words stay in the field.
              void mutate();
            }}
          >
            Try again
          </Button>
        )}
        {query.length > 1 ? (
          <ul className="divide-rule divide-y overflow-y-auto overscroll-contain px-3 pt-2 pb-8">
            {found?.results.map((hit) => (
              <li key={hit.passage_id}>
                <button
                  type="button"
                  className="hover:bg-wash w-full rounded-md px-3 py-3 text-left transition-colors"
                  onClick={() => onPassage(hit.seq)}
                >
                  <span className="text-soft mb-1 block text-sm">{hit.chapter_title}</span>
                  <span lang="en" className="font-book block text-lg leading-snug">
                    {hit.excerpt}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <nav aria-label="Chapters" className="overflow-y-auto overscroll-contain px-3 pt-4 pb-8">
            <h3 className="text-soft mb-2 px-3 text-sm font-medium">
              {words.trim() ? "Enter at least two characters to search" : "Chapters"}
            </h3>
            <ul className="space-y-1">
              {book.chapters.map((chapter) => (
                <li key={chapter.id}>
                  <button
                    ref={chapter.ordinal === current ? here : undefined}
                    type="button"
                    aria-current={chapter.ordinal === current ? "true" : undefined}
                    className="hover:bg-paper aria-[current=true]:bg-wash aria-[current=true]:text-voice group flex min-h-12 w-full items-baseline gap-3 rounded-lg px-3 py-3 text-left transition-colors aria-[current=true]:font-semibold"
                    onClick={() => onChapter(chapter)}
                  >
                    <span className="text-soft w-5 shrink-0 text-right text-sm tabular-nums group-aria-[current=true]:text-current">
                      {chapter.ordinal}
                    </span>
                    <span className="min-w-0 flex-1 break-words">{chapter.title}</span>
                    {chapter.ordinal === current ? (
                      <span
                        aria-hidden
                        className="bg-voice size-2 shrink-0 self-center rounded-full"
                      />
                    ) : (
                      chapter.last_seq <= furthest && (
                        <span className="text-soft self-center">
                          <CheckIcon className="size-4" />
                          <span className="sr-only">Read</span>
                        </span>
                      )
                    )}
                  </button>
                </li>
              ))}
            </ul>
          </nav>
        )}
      </SheetContent>
    </Sheet>
  );
}
