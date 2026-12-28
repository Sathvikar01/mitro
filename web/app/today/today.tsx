"use client";

import Link from "next/link";
import { type CSSProperties, type ReactNode, useMemo, useState } from "react";
import { toast } from "sonner";
import useSWR, { useSWRConfig } from "swr";

import { Jacket } from "@/components/jacket";
import { Loading, Problem } from "@/components/loading";
import { SiteHeader } from "@/components/site-header";
import { BriefingView } from "@/components/today/briefing";
import { ReplyToBriefing } from "@/components/today/reply";
import { StorySoFar } from "@/components/today/story";
import { Week } from "@/components/today/week";
import { Button, buttonVariants } from "@/components/ui/button";
import { Waterline } from "@/components/voice/waterline";
import { Water } from "@/components/water";
import { COLUMN } from "@/lib/column";
import { ApiError, messageOf, send } from "@/lib/api";
import { briefingWords, problemIn } from "@/lib/briefing-words";
import { historyPath, journal } from "@/lib/journal";
import { languageOf } from "@/lib/languages";
import { percentRead, wordsAt } from "@/lib/text";
import { placeIn, planText, todayPath } from "@/lib/today";
import type { Book, Briefing, Chapter, History, Profile, Today as Day } from "@/lib/types";
import { getWithPlace } from "@/lib/unsaved";

import { Welcome } from "./welcome";

/** The button that the reader pressed goes away, so the focus goes to what came for it. */
const focusOn = (id: string) =>
  requestAnimationFrame(() => document.getElementById(id)?.focus({ preventScroll: true }));

/** Back to the book first. The briefing, the reply and the last notes stand under it. */
export function Today() {
  const {
    data: books,
    error,
    mutate,
  } = useSWR<Book[]>("/books", getWithPlace, {
    dedupingInterval: 0, // A short visit to a book already changes its place.
  });
  const [chosen, setChosen] = useState<string | null>(null);

  if (error && !books)
    return (
      <Frame>
        <Problem message={messageOf(error)} onRetry={() => mutate()} />
      </Frame>
    );
  if (!books)
    return (
      <Frame>
        <Loading label="Opening your books" />
      </Frame>
    );

  const reading = books.filter((b) => b.last_read_at && !b.completed_at);
  const started = reading.length > 0 || books.some((b) => b.completed_at);
  if (!started) return <Welcome books={books} />;
  const open = reading.find((b) => b.id === chosen) ?? reading[0];

  function choose(book: Book) {
    setChosen(book.id);
    window.scrollTo({ top: 0, behavior: "smooth" });
    focusOn("open-book");
  }
  return <Day open={open} others={reading.filter((b) => b !== open)} onChoose={choose} />;
}

function Frame({ children }: { children: ReactNode }) {
  return (
    <>
      <SiteHeader />
      {children}
    </>
  );
}

function Day({
  open,
  others,
  onChoose,
}: {
  open: Book | undefined;
  others: Book[];
  onChoose: (book: Book) => void;
}) {
  const path = todayPath(open?.id);
  const { mutate: mutateAny } = useSWRConfig();
  const {
    data: today,
    error,
    mutate,
  } = useSWR<Day>(path, getWithPlace, {
    dedupingInterval: 0,
    keepPreviousData: true, // The week stays on the page when another book comes to the top.
    shouldRetryOnError: false,
  });
  const { data: me } = useSWR<Profile>("/me");
  // Counts what the reader changed here, so that the same place gets a new briefing.
  const [changes, setChanges] = useState(0);
  const mine = today?.book && today.book.id === open?.id ? today : null;
  const wanted = mine && !mine.briefing && !mine.hidden ? open : null;
  const writing = useSWR(
    wanted ? ["/companion/briefing", wanted.id, wanted.current_seq, changes] : null,
    ([path, book_id]) => send<Briefing>("POST", path as string, { body: { book_id } }),
    {
      revalidateOnReconnect: false,
      shouldRetryOnError: false,
      onSuccess: (briefing) =>
        void mutate((now) => now && { ...now, briefing }, { revalidate: false }),
    },
  );

  const briefing = mine && !mine.hidden ? mine.briefing : null;
  // The briefing is in the language of the answers.
  const language = briefing?.language ?? me?.answer_language ?? "en";
  const words = briefingWords(language);
  const changed = () => {
    setChanges((count) => count + 1);
    void mutate();
  };
  // For the book of this moment: the reader can choose another one before the reply comes.
  const change = (part: Partial<Day>) =>
    mutateAny<Day>(path, (now) => now && { ...now, ...part }, { revalidate: false });

  async function hide(hidden: boolean) {
    try {
      await send("PUT", "/companion/briefing/hidden", { body: { book_id: open!.id, hidden } });
      await change({ hidden });
      focusOn(hidden ? "show-briefing" : "open-book");
    } catch (problem) {
      toast.error(<span lang={language}>{problemIn(language, problem)}</span>);
    }
  }

  async function addStory() {
    const briefing = await send<Briefing>("POST", "/companion/briefing", {
      body: { book_id: open!.id, story: true },
    });
    await change({ briefing });
    focusOn("briefing");
    return briefing;
  }

  const nothingToSay = writing.error instanceof ApiError && writing.error.status === 409;
  const problem = error ?? (wanted && !nothingToSay ? writing.error : null);
  return (
    <>
      <h1 className="sr-only">Today</h1>
      <OpenBook book={open} plan={mine?.plan ? planText(mine.plan) : null} />

      {open && (
        <div className={COLUMN}>
          {briefing && (
            <BriefingView
              key={briefing.id}
              briefing={briefing}
              onHide={() => void hide(true)}
              onStory={addStory}
              onChanged={changed}
            />
          )}
          {mine?.hidden && (
            <p lang={language} className="text-soft pt-14">
              {words.hidden}{" "}
              <button
                id="show-briefing"
                type="button"
                className="link tap"
                onClick={() => void hide(false)}
              >
                {words.show}
              </button>
            </p>
          )}
          <div role="status">
            {writing.isValidating && !briefing && (
              <div lang={language} className="max-w-[38rem] pt-16">
                <p className="display text-title">{words.preparing}</p>
                <Waterline className="mt-6" line={{ mode: "thinking" }} />
                <p className="text-soft mt-4">{words.startNow}</p>
              </div>
            )}
          </div>
          {problem && !briefing && !mine?.hidden && !writing.isValidating && (
            <p lang={language} className="text-soft pt-14">
              {words.none} {problemIn(language, problem)}{" "}
              <button
                type="button"
                className="link tap"
                onClick={() => void (error ? mutate() : writing.mutate())}
              >
                {words.again}
              </button>
            </p>
          )}
          {today && <StorySoFar key={`story ${open.id}`} bookId={open.id} />}
          {today && (
            <ReplyToBriefing
              key={open.id}
              bookId={open.id}
              language={me?.answer_language}
              onPlan={changed}
            />
          )}
        </div>
      )}

      {/* These wait for the briefing, or it would push them down. */}
      {(today || error) && (
        <>
          {others.length > 0 && <AlsoOpen books={others} onChoose={onChoose} />}
          <LastNotes />
        </>
      )}
      {today && (
        <div className={`${COLUMN} pt-20`}>
          <Week week={today.week} />
        </div>
      )}
    </>
  );
}

/** The book that the reader is in, on the water. One press, and they read again. */
function OpenBook({ book, plan }: { book: Book | undefined; plan: string | null }) {
  const { data: chapter } = useSWR<Chapter>(
    book && `/books/${book.id}/chapters/${book.current_chapter}`,
  );
  if (!book) {
    return (
      <section className="on-water">
        <Water />
        <SiteHeader water />
        <div className={`${COLUMN} py-20 lg:py-32`}>
          <p className="display text-page max-w-[15ch]">You have finished your open books.</p>
          <Link href="/library" className={buttonVariants({ size: "lg", className: "mt-10" })}>
            Pick your next book
          </Link>
        </div>
      </section>
    );
  }
  const line = chapter && wordsAt(chapter.passages, book.current_passage_id);
  return (
    <section className="on-water">
      <Water />
      <SiteHeader water />
      <div
        key={book.id}
        className={`${COLUMN} grid gap-x-16 gap-y-8 pt-6 pb-14 md:grid-cols-[minmax(0,1fr)_15rem] md:items-center md:pt-12 md:pb-24 lg:grid-cols-[minmax(0,1fr)_19rem] lg:gap-x-24`}
      >
        <div className="min-w-0 max-md:order-2">
          <h2
            id="open-book"
            tabIndex={-1}
            lang={languageOf(book.title)}
            className="display text-page outline-none"
          >
            <span className="line">
              <span>{book.title}</span>
            </span>
          </h2>
          <p className="rise text-lead mt-4" style={{ "--i": 2 } as CSSProperties}>
            {book.current_chapter_title}, chapter {book.current_chapter} of {book.chapter_count}
          </p>
          <p
            lang="en"
            className="rise font-book mt-6 line-clamp-3 min-h-[4.65em] max-w-[34rem] text-[clamp(1.125rem,0.5vw+1rem,1.375rem)] leading-[1.55] italic"
            style={{ "--i": 3 } as CSSProperties}
          >
            {line}
          </p>
          <div
            className="rise mt-7 flex flex-wrap items-center gap-x-6 gap-y-3"
            style={{ "--i": 4 } as CSSProperties}
          >
            <Link
              href={`/read/${book.id}`}
              className={buttonVariants({
                size: "lg",
                className: "[--fill:var(--leaf)] max-sm:w-full",
              })}
            >
              Continue reading
            </Link>
            <p>{percentRead(book.furthest_seq, book.passage_count)}% read</p>
          </div>
          {plan && <p className="mt-5">Today’s plan: {plan}</p>}
        </div>
        <Link
          href={`/read/${book.id}`}
          tabIndex={-1}
          aria-hidden
          className="opens block w-36 max-md:order-1 sm:w-44 md:w-full"
        >
          <span className="floats block">
            <Jacket book={book} />
          </span>
        </Link>
      </div>
    </section>
  );
}

function AlsoOpen({ books, onChoose }: { books: Book[]; onChoose: (book: Book) => void }) {
  return (
    <section className={`${COLUMN} pt-24`}>
      <h2 className="display text-title">Also open</h2>
      <ul className="mt-8 grid gap-x-12 gap-y-10 sm:grid-cols-2">
        {books.map((book) => (
          <li key={book.id} className="flex items-center gap-6">
            <Link
              href={`/read/${book.id}`}
              tabIndex={-1}
              aria-hidden
              className="opens w-24 shrink-0"
            >
              <Jacket book={book} />
            </Link>
            <div className="min-w-0">
              <h3 lang={languageOf(book.title)} className="font-book text-xl leading-snug">
                {book.title}
              </h3>
              <p className="text-soft text-small mt-1">
                {book.current_chapter_title}, {percentRead(book.furthest_seq, book.passage_count)}%
                read
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                <Link
                  href={`/read/${book.id}`}
                  aria-label={`Continue: ${book.title}`}
                  className={buttonVariants({ variant: "outline", className: "px-4" })}
                >
                  Continue
                </Link>
                <Button
                  variant="ghost"
                  className="px-4"
                  aria-label={`Briefing for ${book.title}`}
                  onClick={() => onChoose(book)}
                >
                  Briefing
                </Button>
              </div>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

type LastNote = {
  id: string;
  words: string;
  quote: string | null;
  book?: string | null;
  to: string;
};

/** The newest words of the reader: a note or a reflection, with the place it belongs to. */
function LastNotes() {
  const { data: history } = useSWR<History>(historyPath("note", { limit: 3 }));
  const notes = useMemo(
    () =>
      (history ? journal([history]) : []).flatMap((entry): LastNote[] => {
        if (entry.type === "highlight" && entry.item.note) {
          const { id, note, quote, book_id, seq, book_title } = entry.item;
          return [{ id, words: note, quote, book: book_title, to: placeIn(book_id, seq) }];
        }
        if (entry.type === "reflection" && entry.item.payload.text) {
          const { event_id, payload, book_title } = entry.item;
          return [
            { id: event_id, words: payload.text!, quote: null, book: book_title, to: "/history" },
          ];
        }
        return [];
      }),
    [history],
  );
  if (notes.length === 0) return null;
  return (
    <section className={`${COLUMN} pt-24`}>
      <div className="flex items-baseline justify-between gap-6">
        <h2 className="display text-title">In your words</h2>
        <Link href="/memory" className="link">
          Open your journal
        </Link>
      </div>
      <ul className="mt-8 grid gap-x-12 gap-y-10 md:grid-cols-[1.35fr_1fr] md:[&>li:first-child]:row-span-2">
        {notes.map((note, index) => (
          <li key={note.id} className="reveal">
            <p
              lang={languageOf(note.words)}
              className={`font-book line-clamp-6 text-pretty ${index === 0 ? "text-[clamp(1.5rem,1.6vw+1rem,2.25rem)] leading-[1.3]" : "text-xl leading-normal"}`}
            >
              {note.words}
            </p>
            {note.quote && (
              <p lang="en" className="font-book mt-4 line-clamp-2">
                <mark className="mark">{note.quote}</mark>
              </p>
            )}
            <p className="text-small mt-3">
              <Link href={note.to} className="link">
                {note.book ?? "See it in History"}
              </Link>
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}
