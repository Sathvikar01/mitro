"use client";

import Link from "next/link";
import { useSWRConfig } from "swr";

import { ImportBook } from "@/app/library/import-book";
import { Jacket } from "@/components/jacket";
import { LanguageChoice } from "@/components/language-choice";
import { SiteHeader } from "@/components/site-header";
import { COLUMN, SPREAD } from "@/lib/column";
import { languageOf } from "@/lib/languages";
import type { Book } from "@/lib/types";

/** The first visit: a book, a language, and what Mitro keeps. */
export function Welcome({ books }: { books: Book[] }) {
  const { mutate } = useSWRConfig();
  return (
    <>
      <SiteHeader />
      <div className={`${COLUMN} pt-6 md:pt-9`}>
        <section className={`${SPREAD} mb-8 items-center gap-y-4`}>
          <h1 className="display text-page">Pick a book</h1>
          <LanguageChoice legend="Mitro answers in" />
        </section>
        <ul
          aria-label="Books"
          className="grid grid-cols-2 gap-x-6 gap-y-12 sm:grid-cols-3 sm:gap-x-10 lg:grid-cols-4 lg:gap-x-14"
        >
          {books.map((book) => (
            <li key={book.id}>
              <Link
                href={`/read/${book.id}`}
                aria-label={`Start: ${book.title}`}
                className="opens block rounded-sm"
              >
                <Jacket book={book} />
                <span
                  lang={languageOf(book.title)}
                  className="font-book text-lead mt-5 block leading-snug"
                >
                  {book.title}
                </span>
                <span className="text-soft text-small">
                  {[book.author, `${book.chapter_count} chapters`].filter(Boolean).join(", ")}
                </span>
              </Link>
            </li>
          ))}
        </ul>

        <div className="mt-10">
          <ImportBook onImported={() => void mutate("/books")} />
        </div>

        <p className="text-soft text-small mt-8">
          Review or delete what Mitro remembers in{" "}
          <Link href="/memory" className="link">
            your journal
          </Link>
          .
        </p>
      </div>
    </>
  );
}
