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
  if (!data) return <Loading label="Opening your connections" form="list" />;
  return (
    <>
      <p role="status" className="text-soft text-small min-h-6">
        {looking.isLoading && "Checking for connections…"}
      </p>
      {data.length === 0 && !looking.isLoading && (
        <p className="mt-4 max-w-[40rem] text-pretty">
          No connections yet. Read more of each book.{" "}
          <Link href="/library" className="link">
            Go to your library
          </Link>
        </p>
      )}
      <ul className="divide-rule border-rule mt-2 divide-y border-t *:py-10">
        {data.map((connection) => (
          <li key={connection.id}>
            <h3 className="sr-only">
              {connection.a.book_title} and {connection.b.book_title}
            </h3>
            <ConnectionView connection={connection} onDismissed={() => mutate()} />
          </li>
        ))}
      </ul>
    </>
  );
}
