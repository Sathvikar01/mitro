"use client";

import { useCallback, useState } from "react";
import useSWR, { useSWRConfig } from "swr";

import { Jacket } from "@/components/jacket";
import { Loading, Problem } from "@/components/loading";
import { messageOf } from "@/lib/api";
import type { Book, BookWithChapters } from "@/lib/types";
import { getWithPlace } from "@/lib/unsaved";

import { HabitCheer } from "./habit-cheer";
import { Reader } from "./reader";

export function BookPage({
  bookId,
  at,
  again,
  first,
}: {
  bookId: string;
  at: number | null;
  again: boolean;
  first: boolean;
}) {
  const [visit] = useState(() => crypto.randomUUID());
  // A new key for each visit: the saved place must come from the server, not from a cache.
  const { data, error, mutate } = useSWR<BookWithChapters>(
    [`/books/${bookId}`, visit],
    ([path]) => getWithPlace<BookWithChapters>(path),
    { revalidateOnReconnect: false },
  );
  // The page that the reader came from knows the book. Then its jacket is here at once.
  const { cache } = useSWRConfig();
  const books = cache.get("/books")?.data as Book[] | undefined;
  const shown = data ?? books?.find((book) => book.id === bookId);
  const [open, setOpen] = useState(false);
  const ready = useCallback(() => setOpen(true), []);
  if (error && !data)
    return (
      <div className="mx-auto max-w-[40rem] px-6 pt-28">
        <Problem message={messageOf(error)} onRetry={() => mutate()} />
      </div>
    );
  return (
    <>
      <HabitCheer />
      {shown ? (
        <div
          className="opening bg-paper fixed inset-0 z-50 grid place-items-center overflow-hidden"
          data-open={open}
          role="status"
          aria-label={open ? undefined : "Opening the book"}
        >
          <div className="w-[min(48vw,16rem)]">
            <Jacket book={shown} />
          </div>
        </div>
      ) : (
        <div className="mx-auto max-w-[40rem] px-6 pt-28">
          <Loading label="Opening the book" form="page" />
        </div>
      )}
      {data && <Reader book={data} at={at} again={again} first={first} onReady={ready} />}
    </>
  );
}
