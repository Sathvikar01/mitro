"use client";

import Link from "next/link";
import type { CSSProperties } from "react";
import { useSWRConfig } from "swr";

import { ImportBook } from "@/app/library/import-book";
import { Jacket } from "@/components/jacket";
import { LanguageChoice } from "@/components/language-choice";
import { SiteHeader } from "@/components/site-header";
import { Water } from "@/components/water";
import { COLUMN } from "@/lib/column";
import { languageOf } from "@/lib/languages";
import type { Book } from "@/lib/types";

/** The first visit: a language, a book, and what Mitro keeps. */
export function Welcome({ books }: { books: Book[] }) {
  const { mutate } = useSWRConfig();
  return (
    <>
      <section className="on-water">
        <Water />
        <SiteHeader water />
        <div className={`${COLUMN} pt-10 pb-20 md:pt-20 md:pb-32`}>
          <h1 className="display text-page">
            <span className="line">
              <span>Pick a book.</span>
            </span>
            <span className="line" style={{ "--i": 1 } as CSSProperties}>
              <span>Mitro keeps your place.</span>
            </span>
          </h1>
          <p
            className="rise text-lead mt-6 max-w-[52ch] text-pretty"
            style={{ "--i": 4 } as CSSProperties}
          >
            Read in English. When a passage is not clear, ask about it by voice or in writing. Mitro
            searches only the pages that you have reached.
          </p>
        </div>
      </section>

      <div className={`${COLUMN} grid gap-y-20 pt-14 md:pt-20`}>
        <LanguageChoice legend="Mitro answers in" legendClassName="display text-title mb-5" />

        <section>
          <h2 className="display text-title">Start with one of these</h2>
          <ul className="mt-8 grid grid-cols-2 gap-x-6 gap-y-12 sm:gap-x-10 md:grid-cols-4">
            {books.map((book, index) => (
              <li
                key={book.id}
                className="rise"
                style={{ "--i": 3 + Math.min(index, 8) } as CSSProperties}
              >
                <Link
                  href={`/read/${book.id}`}
                  aria-label={`Start: ${book.title}`}
                  className="opens block rounded-sm"
                >
                  <Jacket book={book} />
                  <span
                    lang={languageOf(book.title)}
                    className="font-book mt-5 block text-lg leading-snug"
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
        </section>

        <ImportBook onImported={() => void mutate("/books")} />

        <section className="grid gap-4 md:grid-cols-[1fr_1.4fr] md:gap-16">
          <h2 className="display text-title">What Mitro remembers</h2>
          <p className="text-lead max-w-[56ch] text-pretty">
            Your place, your highlights and notes, and what you say about your reading. It uses your
            own words and is made not to guess who you are. You can see, correct or delete each
            memory in{" "}
            <Link href="/memory" className="link">
              your journal
            </Link>
            .
          </p>
        </section>
      </div>
    </>
  );
}
