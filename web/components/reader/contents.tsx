"use client";

import { useDeferredValue, useState } from "react";
import useSWR from "swr";

import { Input } from "@/components/ui/input";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import type { BookWithChapters, ChapterRef } from "@/lib/types";

type Found = {
  up_to_seq: number;
  results: { passage_id: string; seq: number; chapter_title: string; excerpt: string }[];
};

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
  const { data: found } = useSWR<Found>(
    open && query.length > 1 ? `/books/${book.id}/search?q=${encodeURIComponent(query)}` : null,
    { keepPreviousData: true },
  );
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="left" className="w-[min(24rem,88vw)] gap-0 overflow-y-auto">
        <SheetHeader className="p-5 pb-3">
          <SheetTitle className="font-book text-2xl leading-tight font-normal">
            {book.title}
          </SheetTitle>
          <SheetDescription className="text-base">
            {[book.author, book.edition_label].filter(Boolean).join(", ")}
          </SheetDescription>
        </SheetHeader>
        <div className="px-5 pb-3">
          <Input
            type="search"
            value={words}
            aria-label="Find words in the part you read"
            placeholder="Find in the part you read"
            onChange={(event) => setWords(event.target.value)}
            className="h-11 text-base md:text-base"
          />
        </div>
        {query.length > 1 ? (
          <ul className="px-2 pb-8 text-base" aria-live="polite">
            {found?.results.length === 0 && (
              <li className="text-ink-soft px-3 py-2">
                Not found in the part you read. The search does not look further ahead.
              </li>
            )}
            {found?.results.map((hit) => (
              <li key={hit.passage_id}>
                <button
                  type="button"
                  className="hover:bg-peacock-wash w-full rounded-md px-3 py-2.5 text-left"
                  onClick={() => onPassage(hit.seq)}
                >
                  <span className="font-book block">{hit.excerpt}</span>
                  <span className="text-ink-soft text-[0.9375rem]">{hit.chapter_title}</span>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <nav aria-label="Chapters" className="px-2 pb-8 text-base">
            <ul>
              {book.chapters.map((chapter) => (
                <li key={chapter.id}>
                  <button
                    type="button"
                    aria-current={chapter.ordinal === current ? "true" : undefined}
                    className="hover:bg-peacock-wash aria-[current=true]:bg-peacock-wash flex w-full items-baseline justify-between gap-3 rounded-md px-3 py-2.5 text-left"
                    onClick={() => onChapter(chapter)}
                  >
                    <span>{chapter.title}</span>
                    {chapter.last_seq <= furthest && (
                      <span className="text-ink-soft text-[0.9375rem]">Read</span>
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
