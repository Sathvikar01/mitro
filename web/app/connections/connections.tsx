"use client";

import Link from "next/link";
import useSWR from "swr";

import { Loading, Problem } from "@/components/loading";
import { ConnectionView } from "@/components/today/connection";
import { useFreshConnections } from "@/components/today/use-fresh-connections";
import { messageOf } from "@/lib/api";
import type { Book, Connection } from "@/lib/types";

export function Connections() {
  const { data, error, mutate } = useSWR<Connection[]>("/connections");
  const { data: books } = useSWR<Book[]>("/books");
  const looking = useFreshConnections(data && books, () => void mutate());

  if (error && !data) return <Problem message={messageOf(error)} onRetry={() => mutate()} />;
  if (!data) return <Loading label="Opening your connections" />;
  return (
    <>
      <h1 className="font-book text-4xl">Connections</h1>
      <p className="text-ink-soft mt-2 max-w-[56ch] text-pretty">
        Places where two of your books touch, only from pages that you have read. The quotes are
        from the books. That they belong together is a guess of Serene, and you can remove it.
      </p>
      <p role="status" className="text-ink-soft mt-4 min-h-6 text-[0.9375rem]">
        {looking.isLoading && "Looking at the pages you have read…"}
      </p>
      {data.length === 0 && !looking.isLoading && (
        <p className="mt-4 max-w-[56ch] text-pretty">
          Nothing here yet. Read some pages in two books, and Serene looks for a connection.{" "}
          <Link href="/library" className="text-peacock underline underline-offset-4">
            Go to your library
          </Link>
        </p>
      )}
      <ul className="mt-4 space-y-8">
        {data.map((connection) => (
          <li key={connection.id}>
            <h2 className="sr-only">
              {connection.a.book_title} and {connection.b.book_title}
            </h2>
            <ConnectionView connection={connection} onDismissed={() => mutate()} />
          </li>
        ))}
      </ul>
    </>
  );
}
