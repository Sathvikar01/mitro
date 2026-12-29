"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  type ComponentProps,
  type ReactNode,
  useDeferredValue,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { toast } from "sonner";
import useSWR from "swr";

import { Changes } from "@/components/changes";
import { ConfirmDelete } from "@/components/confirm-delete";
import { ConnectMemory } from "@/components/connect-memory";
import { CorrectMemory } from "@/components/correct-memory";
import { CloseIcon, DownIcon } from "@/components/icons";
import { Loading, Problem } from "@/components/loading";
import { Older } from "@/components/older";
import { Proof } from "@/components/proof";
import { Tell } from "@/components/tell";
import { Button } from "@/components/ui/button";
import { Choice } from "@/components/ui/choice";
import { ActionItem, ActionMenu } from "@/components/ui/menu";
import { ApiError, messageOf } from "@/lib/api";
import { bookNames } from "@/lib/books";
import { besideOf, focusIfLost, focusOn } from "@/lib/focus";
import { languageOf } from "@/lib/languages";
import { type Linked, linksOf, nameOf } from "@/lib/links";
import { byMonth, foundIn, ownWords, readingOf, whyClosed } from "@/lib/memory";
import {
  correctMemory,
  deleteMemory,
  hideHint,
  linkMemories,
  pinMemories,
  restoreMemory,
  stopMemory,
  tellMitro,
  unlinkMemories,
  widenMemory,
} from "@/lib/memory-actions";
import { localeOf } from "@/lib/today";
import { canPin, MOST_PINS, moved, PIN_CHARACTERS, pinsOf, whyNoPin } from "@/lib/pins";
import type { Edition, Insight, Memory, MemoryLink, Scope } from "@/lib/types";
import { useLatestReading } from "@/lib/use-latest-reading";
import { useMemories } from "@/lib/use-memories";
import { fill, useWords } from "@/lib/words";
import { JOURNAL, SHARED } from "@/lib/words/pages";

import { Find, NO_SEARCH, type Search } from "./find";
import { Noticed } from "./noticed";

const date = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "long", year: "numeric" });

/**
 * One part of the journal: the entries, or the wishes about the answers. Both know all the lists,
 * because a link can point to any of them. `about`: the id of the book from which the reader comes.
 */
export function MemoryCenter({ part, about }: { part: "entries" | "style"; about: string }) {
  const { t, lang } = useWords(JOURNAL);
  const { t: shared } = useWords(SHARED);
  const router = useRouter();
  const { data: editions, mutate: refreshBooks } = useSWR<Edition[]>("/memories/books");
  const [correcting, setCorrecting] = useState<Memory | null>(null);
  const [deleting, setDeleting] = useState<Memory | null>(null);
  const [connecting, setConnecting] = useState<Memory | null>(null);
  const [book, setBook] = useState(about);
  const books = useMemo(() => bookNames(editions ?? []), [editions]);
  // A book can lose its last page here. Then the choice falls back to every book.
  const chosen = books.has(book) ? book : "";
  const pages = useMemories({ part: "pages", book_id: chosen });
  const wishes = useMemories({ part: "wishes" });
  const closed = useMemories({ part: "closed" });
  const pairs = useSWR<MemoryLink[]>("/memory-links");
  const insights = useSWR<Insight[]>("/insights");
  const links = useMemo(() => linksOf(pairs.data ?? []), [pairs.data]);
  const linked = useLinkedMemory([pages.memories, wishes.memories, closed.memories]);

  const [wishBook, setWishBook] = useState("");

  const [search, setSearch] = useState<Search>(NO_SEARCH);
  const { words, ...filters } = search;
  const query = useDeferredValue(words.trim());
  const searching = part === "entries" && query.length > 1;
  const found = useMemories(searching ? { q: query, book_id: chosen, ...filters } : null);
  // A page that opens from a link, or after a correction, can have other words.
  useEffect(() => onNewAddress(() => setSearch(NO_SEARCH)), []);

  // The lists of this moment: another book can be chosen while a request is on its way.
  const refresh = useRef(async () => {});
  useEffect(() => {
    refresh.current = async () => {
      const lists = [pages, wishes, closed, linked, ...(searching ? [found] : [])];
      await Promise.all([
        refreshBooks(),
        pairs.mutate(),
        insights.mutate(),
        ...lists.map((list) => list.refresh()),
      ]);
    };
  });

  // A page that the reader uses again takes the focus when it stands in its new list.
  const restored = useRef("");
  useEffect(() => {
    const id = restored.current;
    const entry = id && document.getElementById(id);
    if (!entry || closed.memories?.some((memory) => memory.id === id)) return;
    restored.current = "";
    focusOn(entry);
  });

  // A link in an answer only has the id. A wish stands in the other part of the journal.
  const elsewhere =
    part === "entries" &&
    [wishes.memories, closed.memories].some((list) =>
      list?.some(({ id, kind }) => id === linked.id && kind === "preference"),
    );
  useEffect(() => {
    if (elsewhere) router.replace(`/memory?show=answers#${linked.id}`);
  }, [elsewhere, linked.id, router]);

  const latest = useLatestReading(refresh);
  const reading = readingOf(latest.outcome);

  const error = wishes.error ?? closed.error ?? pages.error;
  // What Mitro noticed stands above the pages. Coming later, it would push a linked page away.
  const noticing = !insights.data && !insights.error;
  if (!wishes.memories || !closed.memories || noticing) {
    if (!error) return <Loading label="Opening your journal" />;
    return <Problem message={messageOf(error)} onRetry={() => void refresh.current()} />;
  }

  async function change(
    run: () => Promise<unknown>,
    done: string,
    undo?: () => void,
  ): Promise<boolean> {
    try {
      await run();
      await refresh.current();
      toast(done, undo && { action: { label: "Undo", onClick: undo }, duration: 10_000 });
      return true;
    } catch (problem) {
      toast.error(messageOf(problem));
      // Another device was faster. The page then shows what is there now.
      if (problem instanceof ApiError && problem.status === 409) void refresh.current();
      return false;
    }
  }
  const tell = (words: string, scope: Scope) =>
    change(async () => {
      await tellMitro(words, scope, { bookId: wishBook });
      await latest.look();
    }, "Mitro has your words");

  async function restore({ id }: Memory) {
    restored.current = id;
    if (!(await change(() => restoreMemory(id), "Mitro uses this again"))) restored.current = "";
  }
  async function stop(memory: Memory) {
    const beside = besideOf(memory.id);
    const run = () => stopMemory(memory.id);
    if (await change(run, "Mitro does not use this now", () => void restore(memory)))
      focusIfLost(beside);
  }

  async function unlink({ link }: Linked, page: Memory) {
    const { one, two, relation, name } = link;
    const again = () =>
      void change(() => linkMemories(one.id, two.id, relation, name), "The two pages are linked");
    if (await change(() => unlinkMemories(link.id), "Removed the link. Both pages stay", again))
      focusOn(document.getElementById(page.id));
  }

  const pins = pinsOf(wishes.memories);
  const free = wishes.memories.filter(({ pin }) => pin === null);
  const order = (next: Memory[], done: string) => {
    const ids = (list: Memory[]) => list.map(({ id }) => id);
    return change(() => pinMemories(ids(next), ids(pins.pinned)), done);
  };
  const row = {
    onPin: (memory: Memory) => {
      const full = memory.pin ? null : whyNoPin(pins, memory.text);
      if (full) return void toast.error(full); // Before anything is saved.
      void order(
        memory.pin ? pins.pinned.filter(({ id }) => id !== memory.id) : [...pins.pinned, memory],
        memory.pin ? "This is not pinned now" : "This is pinned now",
      );
    },
    wanted: linked.id,
    books,
    links,
    onConnect: setConnecting,
    onUnlink: (one: Linked, page: Memory) => void unlink(one, page),
    // The other page can be about a book that is not on the page now.
    onFollow: () => setBook(""),
    onCorrect: setCorrecting,
    onDelete: setDeleting,
    onStop: (memory: Memory) => void stop(memory),
    onRestore: (memory: Memory) => void restore(memory),
    onWiden: ({ id }: Memory) =>
      void change(() => widenMemory(id), "This counts in every book now"),
  };
  const kept = closed.memories.filter(({ kind }) => (kind === "preference") === (part === "style"));
  return (
    <div lang={lang}>
      <p
        role="status"
        lang="en"
        className="text-soft text-small max-w-[60ch] text-pretty not-empty:mb-4"
      >
        {reading.words}
      </p>
      {reading.next === "ask the reader" && (
        <Button lang="en" variant="outline" className="mb-6" onClick={() => void latest.look()}>
          Try again
        </Button>
      )}
      <div>
        {part === "entries" && !searching && !chosen && (
          <Noticed
            insights={insights.data}
            error={insights.error}
            books={books}
            onChange={insights.mutate}
          />
        )}
        {part === "entries" && (
          <Find
            search={search}
            books={books}
            book={chosen}
            searching={searching}
            onSearch={setSearch}
            onBook={setBook}
          />
        )}
        {pairs.error && !pairs.data && (
          <Problem
            message="Mitro could not open the links between your pages."
            onRetry={() => void pairs.mutate()}
          />
        )}
        {searching ? (
          <Results found={found} query={query} row={row} />
        ) : (
          <>
            {linked.apart && !chosen && (
              <Group title="The page you opened" lang="en">
                <JournalPage memory={linked.apart} status={whyClosed(linked.apart)} {...row} />
              </Group>
            )}
            {part === "entries" ? (
              <>
                {!pages.memories &&
                  (pages.error ? (
                    <Problem
                      message={messageOf(pages.error)}
                      onRetry={() => void pages.refresh()}
                    />
                  ) : (
                    <Loading label="Opening these pages" />
                  ))}
                {pages.memories?.length === 0 && !chosen && !reading.words && (
                  <div lang="en" className="max-w-[34rem]">
                    <h2 className="display text-title">Your first page is still blank</h2>
                    <p className="mt-3 text-pretty">
                      Ask a question, write a note or save a reflection in{" "}
                      <Link href="/library" className="link">
                        a book
                      </Link>
                      . Mitro looks at your words when you leave the book.
                    </p>
                  </div>
                )}
                {byMonth(pages.memories ?? []).map(({ month, memories }) => (
                  <Group key={month} title={month} lang="en">
                    {memories.map((memory) => (
                      <JournalPage key={memory.id} memory={memory} {...row} />
                    ))}
                  </Group>
                ))}
                <Older older={pages.older} label={t.older} />
              </>
            ) : (
              <Group title={t.style} help={t.styleHelp}>
                <Pinned pins={pins} onOrder={order} row={row} />
                {free.map((memory) => (
                  <JournalPage key={memory.id} memory={memory} {...row} />
                ))}
                <li className="py-5" lang="en">
                  <Older older={wishes.older} label="Show older wishes" />
                  <Tell scopes={["all", "book"]} ready={wishBook !== ""} onTell={tell}>
                    <BookOfWish value={wishBook} onChange={setWishBook} />
                  </Tell>
                </li>
              </Group>
            )}
          </>
        )}
      </div>
      {!searching && (kept.length > 0 || closed.older.any) && (
        <details
          className="group border-rule border-t pt-3"
          open={kept.some(({ id }) => id === linked.id) || undefined}
        >
          <summary className="flex min-h-11 w-fit cursor-pointer list-none items-center gap-2 [&::-webkit-details-marker]:hidden">
            <span className="font-medium">{t.notInUse}</span>
            <span className="text-soft tabular-nums">
              {kept.length}
              {closed.older.any && "+"}
            </span>
            <DownIcon className="size-5 transition-transform duration-300 group-open:rotate-180" />
          </summary>
          <p lang="en" className="text-soft mt-1 max-w-[56ch] text-pretty">
            Answers do not use these. Mitro keeps them so that the old version does not come back.
            You can use a page again that you took back.
          </p>
          <ul className="divide-rule mt-3 max-w-[46rem] divide-y">
            {kept.map((memory) => (
              <JournalPage key={memory.id} memory={memory} status={whyClosed(memory)} {...row} />
            ))}
          </ul>
          <Older older={closed.older} label={t.older} />
        </details>
      )}

      <CorrectMemory
        key={correcting?.id}
        memory={correcting}
        language={lang}
        most={correcting?.pin ? Math.min(400, pins.left + [...correcting.text].length) : undefined}
        onClose={() => setCorrecting(null)}
        onSave={async (text, key) => {
          let made = "";
          const saved = await change(async () => {
            made = await correctMemory(correcting!.id, text, key);
          }, "Mitro now uses your version");
          if (!saved) return null;
          window.location.replace(`#${made}`); // The new version opens, and comes into view.
          return made;
        }}
      />
      <ConnectMemory
        memory={connecting}
        books={books}
        links={links.get(connecting?.id ?? "") ?? []}
        onClose={() => setConnecting(null)}
        onSave={({ id }, relation, name) =>
          change(() => linkMemories(connecting!.id, id, relation, name), "The two pages are linked")
        }
        onHide={({ id }) =>
          change(() => hideHint(connecting!.id, id), "Mitro does not show this one again")
        }
      />
      <ConfirmDelete
        open={deleting !== null}
        lang={lang}
        title={t.deleteAsk}
        keep={shared.keep}
        action={shared.delete}
        onClose={() => setDeleting(null)}
        onDelete={async () => {
          const memory = deleting!;
          setDeleting(null);
          const beside = besideOf(memory.id);
          if (await change(() => deleteMemory(memory), "Deleted the page")) focusOn(beside);
        }}
      >
        {t.deleteHelp}
      </ConfirmDelete>
    </div>
  );
}

/** What each entry can do, for all entries of the page. */
type Row = Omit<ComponentProps<typeof JournalPage>, "memory">;

/** One part of the list. On a wide screen its name stands in the margin. */
function Group({
  title,
  help,
  lang,
  children,
}: {
  title: string;
  help?: string;
  lang?: string;
  children: ReactNode;
}) {
  return (
    <section className="mb-10 grid gap-x-12 lg:grid-cols-[12rem_minmax(0,46rem)]">
      <div className="lg:pt-5">
        <h2 lang={lang} className="display text-lead">
          {title}
        </h2>
        {help && <p className="text-soft mt-1 text-sm text-pretty">{help}</p>}
      </div>
      <ul className="divide-rule min-w-0 divide-y">{children}</ul>
    </section>
  );
}

/** Every page of the journal in which the words stand, also one that answers do not use. */
function Results({
  found,
  query,
  row,
}: {
  found: ReturnType<typeof useMemories>;
  query: string;
  row: Row;
}) {
  const { t } = useWords(JOURNAL);
  const count = found.memories?.length;
  return (
    <section aria-label="Pages that were found">
      <p role="status" lang="en" className="text-soft">
        {count === undefined
          ? !found.error && "Searching…"
          : count
            ? `${count}${found.older.any ? "+" : ""} ${count === 1 ? "page has" : "pages have"} these words`
            : "No page has these words. Try fewer words, or clear the search."}
      </p>
      {!found.memories && found.error && (
        <Problem message={messageOf(found.error)} onRetry={() => void found.refresh()} />
      )}
      <ul className="divide-rule mt-3 max-w-[46rem] divide-y">
        {found.memories?.map((memory) => (
          <JournalPage
            key={memory.id}
            memory={memory}
            status={whyClosed(memory)}
            query={query}
            {...row}
          />
        ))}
      </ul>
      <Older older={found.older} label={t.older} />
    </section>
  );
}

const onNewAddress = (tell: () => void) => {
  window.addEventListener("hashchange", tell);
  return () => window.removeEventListener("hashchange", tell);
};

/**
 * The memory in the address, from a link in an answer. It opens and comes into view once. One that is
 * not in the lists on the page, because it is older, stands `apart`.
 */
function useLinkedMemory(lists: (Memory[] | undefined)[]) {
  const id = useSyncExternalStore(
    onNewAddress,
    () => window.location.hash.slice(1),
    () => "",
  );
  const { data, error, mutate } = useSWR<Memory>(id && `/memories/${id}`);
  const listed = lists.some((list) => list?.some((memory) => memory.id === id));
  const apart = data?.id === id && !error && lists.every(Boolean) && !listed ? data : null;
  const arrived = useRef("");
  useEffect(() => {
    if (!id || arrived.current === id) return;
    if (error instanceof ApiError && [404, 422].includes(error.status)) {
      arrived.current = id;
      toast("This page was deleted, so Mitro no longer has it");
    }
    const page = document.getElementById(id);
    if (!page) return;
    arrived.current = id;
    page.scrollIntoView({ block: "center" });
  });
  return { id: id || null, apart, refresh: mutate };
}

// The menu closes first, and gives the focus back to its button. Then the focus can move on.
const afterMenu = (run: () => void) => void setTimeout(run, 200);
const menuOf = (id: string) =>
  document.getElementById(id)?.querySelector<HTMLElement>("[aria-haspopup=menu]");

/** The words of the reader, one quiet line about them, and a menu with all that can be done. */
function JournalPage({
  memory,
  status,
  query,
  books,
  links,
  wanted,
  onCorrect,
  onConnect,
  onUnlink,
  onFollow,
  onStop,
  onRestore,
  onWiden,
  onPin,
  onDelete,
  onUp,
  onDown,
}: {
  memory: Memory;
  /** Why answers do not use it. */
  status?: string;
  /** The words of a search. The page then shows where they stand. */
  query?: string;
  /** The names of the books, in which two editions differ. */
  books: Map<string, string>;
  links: Map<string, Linked[]>;
  wanted: string | null;
  onCorrect: (memory: Memory) => void;
  /** Link this page with another one. */
  onConnect: (memory: Memory) => void;
  onUnlink: (link: Linked, page: Memory) => void;
  /** The reader goes to the page at the other end of a link. */
  onFollow: () => void;
  onStop: (memory: Memory) => void;
  onRestore: (memory: Memory) => void;
  /** A wish for one book counts in every book from now on. */
  onWiden: (memory: Memory) => void;
  /** Pin a wish, or unpin it. */
  onPin: (memory: Memory) => void;
  onDelete: (memory: Memory) => void;
  /** The place of a pinned wish among the others. */
  onUp?: () => void;
  onDown?: () => void;
}) {
  const { t, lang } = useWords(JOURNAL);
  const { t: shared } = useWords(SHARED);
  const [asked, setAsked] = useState<boolean | null>(null);
  const why = useId();
  const open = asked ?? memory.id === wanted;
  const wish = memory.kind === "preference";
  const said = ownWords(memory);
  const book = books.get(memory.book_id ?? "") ?? memory.book_title;
  const found = query ? foundIn(memory, query) : null;
  const day = new Intl.DateTimeFormat(localeOf(lang), { day: "numeric", month: "short" });
  const about = [
    wish ? (book && memory.book_id ? fill(t.onlyIn, { book }) : t.inEvery) : book,
    status,
    found?.event?.chapter_title,
    found?.event && date.format(new Date(found.event.created_at)),
  ].filter(Boolean);
  return (
    <li
      id={memory.id}
      className={`grid grid-cols-[minmax(0,1fr)_auto] items-start gap-x-2 py-4 outline-offset-4 ${memory.id === wanted ? "found" : ""}`}
    >
      <div className="min-w-0 pt-1.5">
        <p
          lang={languageOf(found ? found.pieces.join("") : said)}
          className={`font-book text-lead text-pretty break-words ${status ? "text-soft" : ""}`}
        >
          {found
            ? found.pieces.map((piece, index) =>
                index % 2 ? (
                  <mark key={index} className="mark">
                    {piece}
                  </mark>
                ) : (
                  piece
                ),
              )
            : said}
        </p>
        <p className="text-soft mt-1 text-sm break-words">
          <time dateTime={memory.updated_at}>{day.format(new Date(memory.updated_at))}</time>
          {about.length > 0 && `, ${about.join(", ")}`}
        </p>
        {!status && links.has(memory.id) && (
          <ul aria-label={t.linked} className="border-rule mt-3 space-y-3 border-l-2 pl-4">
            {links.get(memory.id)!.map((one) => (
              <li key={one.link.id} className="text-sm">
                <p lang="en" className="text-soft break-words">
                  {nameOf(one.link)}
                </p>
                <p
                  lang={languageOf(ownWords(one.other))}
                  className="font-book line-clamp-2 text-base leading-6 break-words"
                >
                  <a href={`#${one.other.id}`} className="link" onClick={onFollow}>
                    {ownWords(one.other)}
                  </a>
                </p>
                <button
                  type="button"
                  aria-label={`${t.removeLink}: ${one.other.text}`}
                  onClick={() => onUnlink(one, memory)}
                  className="text-soft hover:text-voice min-h-11 text-left transition-colors"
                >
                  {t.removeLink}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      <ActionMenu label={fill(shared.actions, { name: memory.text })} className="-mr-2.5">
        <ActionItem
          lang={lang}
          onClick={() => {
            setAsked(true);
            afterMenu(() => {
              const panel = document.getElementById(why);
              panel?.focus({ preventScroll: true });
              panel?.scrollIntoView({ block: "nearest" });
            });
          }}
        >
          {t.source}
        </ActionItem>
        {!status && (
          <>
            <ActionItem lang={lang} onClick={() => onCorrect(memory)}>
              {t.correct}
            </ActionItem>
            {!wish && (
              <ActionItem lang={lang} onClick={() => onConnect(memory)}>
                {t.link}
              </ActionItem>
            )}
            {canPin(memory) && (
              <ActionItem lang={lang} onClick={() => onPin(memory)}>
                {memory.pin ? t.unpin : t.pin}
              </ActionItem>
            )}
            {onUp && (
              <ActionItem lang={lang} onClick={onUp}>
                {t.up}
              </ActionItem>
            )}
            {onDown && (
              <ActionItem lang={lang} onClick={onDown}>
                {t.down}
              </ActionItem>
            )}
            {wish && memory.book_id && (
              <ActionItem lang={lang} onClick={() => onWiden(memory)}>
                {t.widen}
              </ActionItem>
            )}
            <ActionItem lang={lang} onClick={() => onStop(memory)}>
              {t.stop}
            </ActionItem>
          </>
        )}
        {memory.status === "retracted" && (
          <ActionItem lang={lang} onClick={() => onRestore(memory)}>
            {t.useAgain}
          </ActionItem>
        )}
        <ActionItem lang={lang} danger onClick={() => onDelete(memory)}>
          {shared.delete}
        </ActionItem>
      </ActionMenu>
      {open && (
        <section
          id={why}
          tabIndex={-1}
          aria-label={t.source}
          className="bg-wash rise col-span-2 mt-3 rounded-xl py-2 pr-2 pb-5 pl-5"
        >
          <div className="flex items-center justify-between gap-4">
            <h3 className="font-medium">{t.source}</h3>
            <Button
              variant="ghost"
              size="icon"
              aria-label={shared.close}
              title={shared.close}
              onClick={() => {
                setAsked(false);
                menuOf(memory.id)?.focus({ preventScroll: true });
              }}
            >
              <CloseIcon />
            </Button>
          </div>
          <ul lang="en" className="mt-1 space-y-5 pr-3">
            {memory.saved && (
              <li className="text-soft text-small">You saved these words yourself.</li>
            )}
            {said !== memory.text && (
              <li>
                <p className="text-soft text-small">What Mitro understood. It can be wrong.</p>
                <p className="mt-1">{memory.text}</p>
              </li>
            )}
            {memory.evidence.map((event) => (
              <li key={event.event_id}>
                <Proof event={event} />
              </li>
            ))}
            {(memory.supersedes_id || memory.status === "superseded") && (
              <li className="space-y-3">
                <p className="text-soft text-small">How this changed</p>
                <Changes memory={memory} />
              </li>
            )}
          </ul>
        </section>
      )}
    </li>
  );
}

/** The wishes that go into every answer, in the order of the reader, and the space for them. */
function Pinned({
  pins: { pinned, used },
  onOrder,
  row,
}: {
  pins: ReturnType<typeof pinsOf>;
  onOrder: (next: Memory[], done: string) => Promise<boolean>;
  row: Row;
}) {
  const { t } = useWords(JOURNAL);
  const move = (index: number, by: 1 | -1) => () =>
    void onOrder(moved(pinned, index, by), "The order is saved").then(() =>
      menuOf(pinned[index].id)?.focus(),
    );
  return (
    <li className="py-5">
      <section aria-label={t.pinned}>
        <h3 className="font-medium">{t.pinned}</h3>
        <p lang="en" className="text-soft mt-1 text-sm text-pretty">
          {pinned.length
            ? "Mitro uses these each time, whatever the question is. The first one counts most."
            : "Pin a wish, and Mitro uses it each time, whatever the question is. Mitro never pins one itself."}{" "}
          <span className="tabular-nums">
            {pinned.length} of {MOST_PINS} wishes, {used} of {PIN_CHARACTERS} characters.
          </span>
        </p>
        {pinned.length > 0 && (
          <ol className="divide-rule mt-1 divide-y">
            {pinned.map((memory, index) => (
              <JournalPage
                key={memory.id}
                memory={memory}
                {...row}
                onUp={index > 0 ? move(index, -1) : undefined}
                onDown={index < pinned.length - 1 ? move(index, 1) : undefined}
              />
            ))}
          </ol>
        )}
      </section>
    </li>
  );
}

/** Any book of the library, also one without a page in the Journal. */
function BookOfWish({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const { data: library } = useSWR<Edition[]>("/books");
  const names = useMemo(() => bookNames(library ?? []), [library]);
  return (
    <div className="mt-3">
      <Choice
        label="The book"
        value={value}
        options={[["", "Choose a book"], ...names]}
        onChange={onChange}
      />
    </div>
  );
}
