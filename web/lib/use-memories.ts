"use client";

import { useMemo } from "react";
import useSWRInfinite from "swr/infinite";

import { type Filter, memoriesPath, PAGE } from "./memory";
import type { Memory } from "./types";

/** The memories that fit a filter, page by page. */
export function useMemories(filter: Filter | null) {
  const { data, error, size, setSize, isValidating, mutate } = useSWRInfinite<Memory[]>(
    (_, previous: Memory[] | null) =>
      !filter || (previous && previous.length < PAGE)
        ? null
        : memoriesPath(filter, previous?.at(-1)),
    // A change of one memory can move another one, so no part of the list is old.
    { revalidateAll: true },
  );
  return {
    memories: useMemo(() => data?.flat(), [data]),
    error,
    refresh: mutate,
    older: {
      any: data?.at(-1)?.length === PAGE,
      waiting: isValidating && size > (data?.length ?? 0),
      error,
      show: () => void setSize(size + 1),
    },
  };
}
