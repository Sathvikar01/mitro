"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { useSWRConfig } from "swr";

import { ImportBook } from "@/app/library/import-book";
import { BackIcon, DownIcon } from "@/components/icons";
import { Jacket } from "@/components/jacket";
import { keepPath } from "@/components/keep-guest";
import { notSaved, useAnswerLanguage } from "@/components/language-choice";
import { SiteHeader } from "@/components/site-header";
import { Button } from "@/components/ui/button";
import { useAccount } from "@/lib/account";
import { COLUMN } from "@/lib/column";
import { focusOn } from "@/lib/focus";
import { LANGUAGES, languageOf } from "@/lib/languages";
import type { Book, Language } from "@/lib/types";
import { fill, rememberedLanguage, rememberLanguage, wordsIn } from "@/lib/words";
import { ENTRY } from "@/lib/words/entry";

/** The third step is the first question. The reader page asks it when the address says `first=1`. */
const STEPS = 3;

/** The first visit: a language, a book, and then the first question in that book. */
export function Welcome({ books }: { books: Book[] }) {
  const { me, choose } = useAnswerLanguage();
  const [step, setStep] = useState<1 | 2>(1);
  const [picked, setPicked] = useState<Language | null>(null);
  // The landing page kept a language on this device. A choice in the account is stronger.
  const [remembered] = useState(() => {
    const stored = rememberedLanguage();
    return LANGUAGES.some(({ id }) => id === stored) ? stored : null;
  });
  const saved = me?.answer_language ?? "en";
  const language = picked ?? (saved === "en" ? remembered : null) ?? saved;
  // The words change with the choice, before the server knows about it.
  const { t, lang } = wordsIn(ENTRY, language);

  const heading = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);
  useEffect(() => {
    if (!moved.current) return; // The page itself opened. The focus stays where it is.
    window.scrollTo({ top: 0 });
    focusOn(heading.current);
  }, [step]);
  function go(next: 1 | 2) {
    moved.current = true;
    setStep(next);
  }

  /** The reader goes on at once. Only a choice that is not saved needs a word. */
  async function keep(next: Language) {
    if (me && next === me.answer_language) return;
    const ended = await choose(next);
    if (ended?.why)
      toast.error(notSaved(next, ended.why), {
        action: { label: "Try again", onClick: () => void keep(next) },
      });
  }

  return (
    <div className="setup">
      <SiteHeader quiet />
      <div lang={lang} className={`${COLUMN} pt-6 md:pt-10`}>
        <div className="mx-auto max-w-[52rem]">
          <div className="flex min-h-11 items-center gap-4">
            {step === 2 && (
              <Button variant="ghost" className="-ml-3 px-3" onClick={() => go(1)}>
                <BackIcon /> {t.back}
              </Button>
            )}
            <p className="text-soft text-small">{fill(t.step, { now: step, all: STEPS })}</p>
            <span aria-hidden className="ml-auto flex w-24 gap-1.5">
              {Array.from({ length: STEPS }, (_, index) => (
                <span
                  key={index}
                  className={`h-1 flex-1 rounded-full ${index < step ? "bg-voice" : "bg-rule"}`}
                />
              ))}
            </span>
          </div>
          {/* The other scripts have marks above and below the line. */}
          <h1
            ref={heading}
            className={`display text-page mt-4 ${lang === "en" ? "" : "leading-[1.3]"}`}
          >
            {step === 1 ? t.languageTitle : t.bookTitle}
          </h1>
          <p id="setup-help" className="text-soft mt-3 max-w-[52ch] text-pretty">
            {step === 1 ? t.languageHelp : t.bookHelp}
          </p>
          {step === 1 ? (
            <form
              onSubmit={(event) => {
                event.preventDefault();
                rememberLanguage(language);
                void keep(language);
                go(2);
              }}
            >
              <fieldset aria-describedby="setup-help" className="mt-8">
                <legend className="sr-only">{t.languageTitle}</legend>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
                  {LANGUAGES.map(({ id, own, name }) => (
                    <label
                      key={id}
                      className="border-rule bg-leaf hover:border-voice has-checked:chosen has-focus-visible:outline-ring flex min-h-18 cursor-pointer flex-col justify-center rounded-lg border px-4 py-2 transition-colors has-checked:border-transparent has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
                    >
                      <input
                        type="radio"
                        name="language"
                        value={id}
                        checked={id === language}
                        onChange={() => setPicked(id)}
                        className="sr-only"
                      />
                      <span lang={id} className="text-lead font-medium">
                        {own}
                      </span>
                      {id !== "en" && (
                        <span lang="en" className="text-small opacity-80">
                          {name}
                        </span>
                      )}
                    </label>
                  ))}
                </div>
              </fieldset>
              {/* On a phone the list is longer than the window. The way on stays in view. */}
              <div className="max-sm:bg-paper mt-8 max-sm:sticky max-sm:bottom-0 max-sm:-mx-5 max-sm:px-5 max-sm:py-3">
                <Button type="submit" size="lg" className="max-sm:w-full">
                  {t.next}
                </Button>
              </div>
            </form>
          ) : (
            <BookStep books={books} t={t} />
          )}
        </div>
      </div>
    </div>
  );
}

function BookStep({ books, t }: { books: Book[]; t: Record<keyof typeof ENTRY.en, string> }) {
  const account = useAccount();
  const { mutate } = useSWRConfig();
  const [adding, setAdding] = useState(false);
  const guest = account.status === "in" && account.guest;
  return (
    <>
      <ul className="mt-9 grid grid-cols-2 gap-x-6 gap-y-10 sm:grid-cols-3 sm:gap-x-12">
        {books.map((book) => (
          <li key={book.id}>
            <Link href={`/read/${book.id}?first=1`} className="opens block rounded-sm">
              <Jacket book={book} />
              <span
                lang={languageOf(book.title)}
                className="font-book text-lead mt-5 block leading-snug break-words"
              >
                {book.title}
              </span>
              <span className="text-soft text-small block">
                {book.author && <span lang={languageOf(book.author)}>{book.author}, </span>}
                <span className="inline-block">
                  {fill(t.chapters, { count: book.chapter_count })}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <div className="border-rule mt-12 border-t pt-4">
        <Button
          variant="ghost"
          aria-expanded={adding}
          className="-ml-3 h-auto min-h-11 px-3 py-2 text-left whitespace-normal"
          onClick={() => setAdding(!adding)}
        >
          {t.own}
          <DownIcon
            className={`size-4 shrink-0 transition-transform duration-300 ${adding ? "rotate-180" : ""}`}
          />
        </Button>
        {adding &&
          (guest ? (
            <p className="mt-2 max-w-[52ch] text-pretty">
              {t.ownNeeds}{" "}
              <Link
                href={keepPath("/today")}
                className="link inline-flex min-h-11 items-center font-medium"
              >
                {t.create}
              </Link>
            </p>
          ) : (
            <div lang="en" className="mt-4">
              <ImportBook onImported={() => void mutate("/books")} />
            </div>
          ))}
      </div>
    </>
  );
}
