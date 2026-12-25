import useSWR from "swr";

import { send } from "@/lib/api";
import type { Book } from "@/lib/types";

/**
 * Looks once for each place whether two read books meet. A failure is silent: the next visit
 * looks again, and nothing on the page depends on it.
 */
export function useFreshConnections(books: Book[] | undefined, onFound: () => void) {
  const started = books?.filter((book) => book.last_read_at) ?? [];
  const places = started.map((book) => `${book.id}:${book.furthest_seq}`).sort();
  return useSWR(
    started.length > 1 ? ["/connections/refresh", ...places] : null,
    ([path]) => send<{ outcome: "found" | "none" | "idle" }>("POST", path),
    {
      revalidateIfStale: false,
      revalidateOnReconnect: false,
      shouldRetryOnError: false,
      onSuccess: ({ outcome }) => outcome === "found" && onFound(),
    },
  );
}
