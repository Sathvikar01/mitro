import type { Metadata } from "next";

import { BookPage } from "@/components/reader/book-page";
import { RequireReader } from "@/components/require-reader";

export const metadata: Metadata = { title: "Reading" };

export default async function ReadPage({ params, searchParams }: PageProps<"/read/[bookId]">) {
  const { bookId } = await params;
  const { at, from, first } = await searchParams;
  const seq = Number(at);
  return (
    <RequireReader>
      <BookPage
        bookId={bookId}
        at={Number.isInteger(seq) && seq > 0 ? seq : null}
        again={from === "start"}
        first={first === "1"}
      />
    </RequireReader>
  );
}
