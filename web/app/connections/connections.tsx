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
      <p role="status" className="text-soft text-small min-h-6">
        {looking.isLoading && "Looking at the pages you have read…"}
      </p>
      {data.length === 0 && !looking.isLoading && (
        <p className="mt-4 max-w-[56ch] text-pretty">
          Nothing fits well enough yet. Read more pages in two books, and Mitro looks again another
          day.{" "}
          <Link href="/library" className="link">
            Go to your library
          </Link>
        </p>
      )}
      <ul className="mt-6 space-y-20">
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
