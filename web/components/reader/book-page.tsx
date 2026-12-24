"use client";

import { useState } from "react";
import useSWR from "swr";

import { Loading, Problem } from "@/components/loading";
import { messageOf } from "@/lib/api";
import type { BookWithChapters } from "@/lib/types";
import { getWithPlace } from "@/lib/unsaved";

import { Reader } from "./reader";

export function BookPage({ bookId, at }: { bookId: string; at: number | null }) {
  const [visit] = useState(() => crypto.randomUUID());
  // A new key for each visit: the saved place must come from the server, not from a cache.
  const { data, error, mutate } = useSWR<BookWithChapters>(
    [`/books/${bookId}`, visit],
    ([path]) => getWithPlace<BookWithChapters>(path),
    { revalidateOnReconnect: false },
  );
  if (error && !data) return <Problem message={messageOf(error)} onRetry={() => mutate()} />;
  if (!data) return <Loading label="Opening the book" />;
  return <Reader book={data} at={at} />;
}
