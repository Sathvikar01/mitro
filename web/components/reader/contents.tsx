"use client";

import { useDeferredValue, useRef, useState } from "react";
import useSWR from "swr";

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

export function Contents({
  book,
  current,
  furthest,
  open,
  onOpenChange,
  onChapter,
  onPassage,
}: {
  book: BookWithChapters;
  current: number;
  furthest: number;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onChapter: (chapter: ChapterRef) => void;
  onPassage: (seq: number) => void;
}) {
  const [words, setWords] = useState("");
  const query = useDeferredValue(words.trim());
  const field = useRef<HTMLInputElement>(null);
  const searching = open && query.length > 1;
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
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="left">
        <div className="p-6 pr-14 pb-4">
          <SheetTitle>{book.title}</SheetTitle>
          <SheetDescription className="mt-1">
            {[book.author, book.edition_label].filter(Boolean).join(", ")}
          </SheetDescription>
        </div>
        <div className="px-6 pb-4">
          <Input
            ref={field}
            type="search"
            value={words}
            aria-label="Find words in the part you read"
            placeholder="Find in the part you read"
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
              field.current?.focus(); // This button goes away. The words stay in the field.
              void mutate();
            }}
          >
            Try again
          </Button>
        )}
        {query.length > 1 ? (
          <ul className="px-3 pb-8">
            {found?.results.map((hit) => (
              <li key={hit.passage_id}>
                <button
                  type="button"
                  className="hover:bg-wash w-full rounded-md px-3 py-2.5 text-left transition-colors"
                  onClick={() => onPassage(hit.seq)}
                >
                  <span lang="en" className="font-book block text-lg">
                    {hit.excerpt}
                  </span>
                  <span className="text-soft text-small">{hit.chapter_title}</span>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <nav aria-label="Chapters" className="px-3 pb-8">
            <ul>
              {book.chapters.map((chapter) => (
                <li key={chapter.id}>
                  <button
                    type="button"
                    aria-current={chapter.ordinal === current ? "true" : undefined}
                    className="hover:bg-wash aria-[current=true]:bg-aqua group flex w-full items-baseline justify-between gap-3 rounded-md px-3 py-2.5 text-left transition-colors aria-[current=true]:text-[#14302f]"
                    onClick={() => onChapter(chapter)}
                  >
                    <span>{chapter.title}</span>
                    {chapter.last_seq <= furthest && (
                      <span className="text-soft text-small group-aria-[current=true]:text-current">
                        Read
                      </span>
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
