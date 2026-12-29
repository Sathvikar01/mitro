"use client";

import Link from "next/link";
import { type ReactNode, useMemo, useState } from "react";
import { toast } from "sonner";
import useSWR, { useSWRConfig } from "swr";

import { DownIcon, ExplainIcon } from "@/components/icons";
import { Jacket } from "@/components/jacket";
import { KeepGuest } from "@/components/keep-guest";
import { Loading, Problem } from "@/components/loading";
import { PageHead } from "@/components/page-head";
import { SiteHeader } from "@/components/site-header";
import { BriefingView } from "@/components/today/briefing";
import { ReplyToBriefing } from "@/components/today/reply";
import { Sessions } from "@/components/today/sessions";
import { StorySoFar } from "@/components/today/story";
import { Habits } from "@/components/today/habits";
import { Week } from "@/components/today/week";
import { buttonVariants } from "@/components/ui/button";
import { Refusal } from "@/components/ui/refusal";
import { VoicePlayer } from "@/components/voice/player";
import { Waterline } from "@/components/voice/waterline";
import { Water } from "@/components/water";
import { ApiError, getAudio, messageOf, send } from "@/lib/api";
import { COLUMN } from "@/lib/column";
import { briefingWords, problemIn } from "@/lib/briefing-words";
import { newestUnseen, TITLES } from "@/lib/insights";
import { historyPath, journal } from "@/lib/journal";
import { languageOf } from "@/lib/languages";
import { percentRead } from "@/lib/text";
import { bestParts, placeIn, planText, todayPath } from "@/lib/today";
import type { Book, Briefing, Chapter, History, Insight, Profile, Today as Day } from "@/lib/types";
import { getWithPlace } from "@/lib/unsaved";
import { fill, useWords } from "@/lib/words";
import { NAV } from "@/lib/words/nav";
import { SHARED, TODAY } from "@/lib/words/pages";

import { Welcome } from "./welcome";

/** The button that the reader pressed goes away, so the focus goes to what came for it. */
const focusOn = (id: string) =>
  requestAnimationFrame(() => document.getElementById(id)?.focus({ preventScroll: true }));

/** Back to the book, with your eyes or your ears. The words of the briefing stand under it. */
export function Today() {
  const {
    data: books,
    error,
    mutate,
  } = useSWR<Book[]>("/books", getWithPlace, {
    dedupingInterval: 0, // A short visit to a book already changes its place.
  });
  const { t, lang } = useWords(TODAY);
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
        <div lang={lang}>
          <Loading label={t.opening} form="list" />
        </div>
      </Frame>
    );

  const reading = books.filter((b) => b.last_read_at && !b.completed_at);
  const started = reading.length > 0 || books.some((b) => b.completed_at);
  if (!started) return <Welcome books={books} />;
  const open = reading.find((b) => b.id === chosen) ?? reading[0];

  function choose(book: Book) {
    setChosen(book.id);
    window.scrollTo({
      top: 0,
      behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
        ? "instant"
        : "smooth",
    });
    focusOn("open-book");
  }
  return <Day open={open} others={reading.filter((b) => b !== open)} onChoose={choose} />;
}

function Frame({ children }: { children: ReactNode }) {
  return (
    <>
      <SiteHeader />
      <div className={`${COLUMN} pt-10 md:pt-16`}>{children}</div>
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
  const { t, lang } = useWords(TODAY);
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
  // Asked for here, beside the plan. The panel that shows it comes only after the plan.
  useSWR("/companion/habits", { shouldRetryOnError: false });
  // Counts what the reader changed here, so that the same place gets a new briefing.
  const [changes, setChanges] = useState(0);
  const [whole, setWhole] = useState<string | null>(null); // The briefing that shows every part.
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

  // The plan, the week and a saved briefing come together, and not one after the other.
  if (!today && !error) return <Loading label={t.opening} form="list" />;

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
  const says = (kind: Briefing["parts"][number]["kind"]) =>
    briefing !== null && bestParts(briefing.parts).best.some((part) => part.kind === kind);
  return (
    <>
      {open ? (
        <OpenBook
          book={open}
          others={others}
          onChoose={onChoose}
          plan={
            mine?.plan && !says("plan")
              ? planText(mine.plan, lang, open.current_chapter_title)
              : null
          }
        >
          {briefing && (
            <VoicePlayer
              key={briefing.id}
              load={() => getAudio(`/companion/briefings/${briefing.id}/audio`)}
              name={words.listen}
              place={words.position}
              language={language}
              length={briefing.audio_seconds}
              // The voice speaks every part, so the page shows every part.
              onListen={() => setWhole(briefing.id)}
              onGone={changed}
            />
          )}
        </OpenBook>
      ) : (
        <>
          <SiteHeader />
          <div lang={lang}>
            <PageHead title={t.allDone}>
              <Link href="/library" className="link tap">
                {t.nextBook}
              </Link>
            </PageHead>
          </div>
        </>
      )}
      <div className={COLUMN}>
        <KeepGuest className="mt-5" />
      </div>

      <div
        className={`${COLUMN} mt-5 grid items-start gap-4 md:mt-10 lg:grid-cols-[minmax(0,1fr)_20rem] lg:gap-12`}
      >
        <div className="min-w-0 space-y-4 md:space-y-6">
          {briefing && (
            <BriefingView
              key={briefing.id}
              briefing={briefing}
              all={whole === briefing.id}
              onAll={(all) => setWhole(all ? briefing.id : null)}
              onHide={() => void hide(true)}
              onStory={addStory}
              onChanged={changed}
            />
          )}
          {mine?.hidden && (
            <p lang={language} className="text-soft py-2">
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
              <div lang={language} className="max-w-[38rem] py-2">
                <p className="display text-title">{words.preparing}</p>
                <Waterline className="mt-4" line={{ mode: "thinking" }} />
                <p className="text-soft mt-4">{words.startNow}</p>
              </div>
            )}
          </div>
          {problem && !briefing && !mine?.hidden && !writing.isValidating && (
            <div lang={language} className="text-soft py-2">
              <p>{words.none}</p>
              <Refusal error={problem} />
              <button
                type="button"
                className="link tap"
                onClick={() => void (error ? mutate() : writing.mutate())}
              >
                {words.again}
              </button>
            </div>
          )}
          {open && today && (
            <div className="divide-rule border-rule divide-y border-y">
              <StorySoFar key={`story ${open.id}`} bookId={open.id} />
              <ReplyToBriefing
                key={open.id}
                bookId={open.id}
                language={me?.answer_language}
                onPlan={changed}
              />
            </div>
          )}
        </div>
        <aside
          lang={lang}
          aria-label={t.yours}
          className="divide-rule min-w-0 divide-y *:py-4 *:first:pt-0"
        >
          <Habits />
          {today && <Week week={today.week} />}
          <Noticed />
          {others.length > 0 && <AlsoOpen books={others} />}
          {today && !says("memory") && <LastNote />}
        </aside>
      </div>
    </>
  );
}

function OpenBook({
  book,
  others,
  onChoose,
  children,
  plan,
}: {
  book: Book;
  others: Book[];
  onChoose: (book: Book) => void;
  plan: string | null;
  children: ReactNode;
}) {
  const { t, lang } = useWords(TODAY);
  const { t: shared } = useWords(SHARED);
  const { t: nav } = useWords(NAV);
  useSWR<Chapter>(`/books/${book.id}/chapters/${book.current_chapter}`);
  const percent = percentRead(book.furthest_seq, book.passage_count);
  return (
    <div lang={lang} className="on-water">
      <Water />
      <SiteHeader water />
      <h1 className="sr-only">{nav.today}</h1>
      <section
        key={book.id}
        aria-labelledby="open-book"
        className={`${COLUMN} grid grid-cols-[minmax(0,1fr)_5.5rem] items-center gap-x-5 gap-y-5 pt-3 pb-6 sm:grid-cols-[minmax(0,1fr)_8rem] md:gap-x-12 md:pt-9 md:pb-14 lg:grid-cols-[minmax(0,1fr)_11rem] lg:gap-x-16`}
      >
        <div className="min-w-0 md:self-end">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
            <p className="font-medium break-words max-sm:text-sm" lang={languageOf(book.title)}>
              {book.title}
            </p>
            {others.length > 0 && (
              <label className="relative -ml-1 inline-flex min-h-11 items-center gap-1 rounded-md px-1 text-sm underline underline-offset-4 hover:bg-current/5 has-focus-visible:outline-2">
                {t.switchBook} <DownIcon className="size-4" />
                <select
                  className="text-ink absolute inset-0 w-full cursor-pointer text-base opacity-0"
                  aria-label={t.switchBook}
                  value={book.id}
                  onChange={(event) => {
                    const next = others.find((other) => other.id === event.target.value);
                    if (next) onChoose(next);
                  }}
                >
                  {[book, ...others].map((option) => (
                    <option key={option.id} value={option.id}>
                      {option.title}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          <h2
            id="open-book"
            tabIndex={-1}
            className="display mt-2 text-[clamp(2.05rem,5vw,4.25rem)] leading-[1.05] break-words outline-none"
          >
            {book.current_chapter_title ?? book.title}
          </h2>
          <div className="text-small mt-4 flex max-w-[27rem] flex-wrap items-center gap-x-4 gap-y-2">
            <span>
              {fill(t.chapterOf, { now: book.current_chapter ?? 1, all: book.chapter_count })}
            </span>
            <span
              aria-hidden
              className="bg-on-water/20 h-1.5 min-w-14 flex-1 overflow-hidden rounded-full max-sm:order-last max-sm:basis-full"
            >
              <span
                className="bg-on-water block h-full rounded-full"
                style={{ width: `${percent}%` }}
              />
            </span>
            <span className="font-medium">{fill(shared.percentRead, { percent })}</span>
          </div>
          {plan && <p className="mt-2 break-words">{fill(t.plan, { plan })}</p>}
        </div>
        <Link
          href={placeIn(book.id)}
          tabIndex={-1}
          aria-hidden
          className="opens block sm:row-span-2"
        >
          <span className="floats block">
            <Jacket book={book} />
          </span>
        </Link>
        <div className="grid min-w-0 items-center gap-x-8 gap-y-3 max-sm:col-span-2 md:self-start lg:grid-cols-[max-content_minmax(0,22rem)]">
          <Link
            href={placeIn(book.id)}
            className={buttonVariants({ size: "lg", className: "gap-3" })}
          >
            <ExplainIcon /> {t.continue}
          </Link>
          {children}
          <div className="lg:col-span-2">
            <Sessions key={book.id} bookId={book.id} />
          </div>
        </div>
      </section>
    </div>
  );
}

/** The other open books. "Switch book" at the top has the briefing of each one. */
function AlsoOpen({ books }: { books: Book[] }) {
  const { t } = useWords(TODAY);
  const { t: shared } = useWords(SHARED);
  return (
    <section>
      <h2 className="font-medium">{t.also}</h2>
      <ul className="mt-1">
        {books.slice(0, 2).map((book) => (
          <li key={book.id}>
            <Link
              href={placeIn(book.id)}
              aria-label={fill(t.continueBook, { title: book.title })}
              className="opens group flex items-center gap-4 py-2"
            >
              <span aria-hidden className="w-10 shrink-0">
                <Jacket book={book} />
              </span>
              <span className="min-w-0">
                <span
                  lang={languageOf(book.title)}
                  className="font-book text-lead line-clamp-2 leading-snug break-words group-hover:underline"
                >
                  {book.title}
                </span>
                <span className="text-soft block text-sm">
                  {fill(shared.chapterRead, {
                    now: book.current_chapter ?? 1,
                    percent: percentRead(book.furthest_seq, book.passage_count),
                  })}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {books.length > 2 && (
        <Link href="/library" className="link text-small inline-flex min-h-11 items-center">
          {t.allBooks}
        </Link>
      )}
    </section>
  );
}

/** The newest thing that Mitro noticed, until the reader has seen it in the journal. */
function Noticed() {
  const { data } = useSWR<Insight[]>("/insights", { shouldRetryOnError: false });
  const insight = newestUnseen(data);
  const last = insight?.pages.at(-1);
  if (!insight || !last) return null;
  return (
    <section>
      <h2 className="display text-[1.55rem] leading-tight">{TITLES[insight.kind]}</h2>
      <p
        lang={languageOf(last.words)}
        className="font-book text-lead mt-3 line-clamp-4 text-pretty break-words"
      >
        {last.words}
      </p>
      <p className="text-small mt-3">
        <Link href="/memory" className="link tap">
          See what Mitro noticed
        </Link>
      </p>
    </section>
  );
}

type Words = { words: string; quote: string | null; book?: string | null; to: string };

/** The newest words of the reader: a note or a reflection, with the place it belongs to. */
function LastNote() {
  const { t } = useWords(TODAY);
  const { data: history } = useSWR<History>(historyPath("note", { limit: 1 }));
  const last = useMemo(
    () =>
      (history ? journal([history]) : []).flatMap((entry): Words[] => {
        if (entry.type === "highlight" && entry.item.note) {
          const { note, quote, book_id, seq, book_title } = entry.item;
          return [{ words: note, quote, book: book_title, to: placeIn(book_id, seq) }];
        }
        if (entry.type === "reflection" && entry.item.payload.text) {
          const { payload, book_title } = entry.item;
          return [{ words: payload.text!, quote: null, book: book_title, to: "/history" }];
        }
        return [];
      })[0],
    [history],
  );
  if (!last) return null;
  return (
    <section>
      <h2 className="font-medium">{t.inWords}</h2>
      <p
        lang={languageOf(last.words)}
        className="font-book text-lead mt-1 line-clamp-3 text-pretty break-words"
      >
        {last.words}
      </p>
      {last.quote && (
        <p lang="en" className="font-book mt-1 line-clamp-1">
          <mark className="mark">{last.quote}</mark>
        </p>
      )}
      <p className="text-small flex flex-wrap gap-x-6">
        <Link
          href={last.to}
          lang={last.book ? languageOf(last.book) : undefined}
          className="link inline-flex min-h-11 items-center"
        >
          {last.book ?? t.seeHistory}
        </Link>
        <Link href="/memory" className="link inline-flex min-h-11 items-center">
          {t.openJournal}
        </Link>
      </p>
    </section>
  );
}
