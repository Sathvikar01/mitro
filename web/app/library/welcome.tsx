"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { LanguageChoice } from "@/components/language-choice";

/** The first visit: a language, a book, and what Mitro keeps. `children` is the list of books. */
export function Welcome({ children }: { children: ReactNode }) {
  return (
    <>
      <p className="font-book max-w-[24ch] text-4xl leading-tight">
        Pick a book. Mitro keeps your place from the first page.
      </p>
      <p className="mt-4 max-w-[56ch] text-pretty">
        Read in English. When a passage is not clear, ask about it in Kannada, Hindi or English, by
        voice or in writing. Mitro searches only the pages that you have reached.
      </p>
      <LanguageChoice
        legend="Mitro answers in"
        legendClassName="text-ink-soft text-lg"
        className="mt-10"
      />
      {children}
      <section className="border-haldi mt-14 max-w-[56ch] border-l-4 pl-5">
        <h2 className="text-ink-soft text-lg">What Mitro remembers</h2>
        <p className="mt-1 text-pretty">
          Your place, your highlights and notes, and what you say about your reading. It uses your
          own words and is made not to guess who you are. You can see, correct or delete each memory
          on the{" "}
          <Link href="/memory" className="text-peacock underline underline-offset-4">
            Memory page
          </Link>
          .
        </p>
      </section>
    </>
  );
}
