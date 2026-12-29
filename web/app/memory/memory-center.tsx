"use client";

import Link from "next/link";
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
import { DownIcon } from "@/components/icons";
import { Loading, Problem } from "@/components/loading";
import { Older } from "@/components/older";
import { Proof } from "@/components/proof";
import { Tell } from "@/components/tell";
import { Button } from "@/components/ui/button";
import { Choice } from "@/components/ui/choice";
import { ApiError, messageOf } from "@/lib/api";
import { bookNames } from "@/lib/books";
import { besideOf, focusIfLost, focusOn } from "@/lib/focus";
import { languageOf } from "@/lib/languages";
import { type Linked, linksOf, nameOf } from "@/lib/links";
import { byMonth, foundIn, ownWords, readingOf, whereOf, whyClosed } from "@/lib/memory";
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
import { canPin, MOST_PINS, moved, PIN_CHARACTERS, pinsOf, whyNoPin } from "@/lib/pins";
import type { Edition, Insight, Memory, MemoryLink, Scope } from "@/lib/types";
import { useLatestReading } from "@/lib/use-latest-reading";
import { useMemories } from "@/lib/use-memories";

import { Find, NO_SEARCH, type Search } from "./find";
import { Noticed } from "./noticed";
import { SaveCopy } from "./save-copy";

const date = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "long", year: "numeric" });
const short = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short" });

/** `about`: the id of the book from which the reader comes. */
export function MemoryCenter({ about }: { about: string }) {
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
  const searching = query.length > 1;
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
  return (
    <>
      <p role="status" className="text-soft text-small min-h-6 max-w-[60ch] text-pretty">
        {reading.words}
      </p>
      {reading.next === "ask the reader" && (
        <Button variant="outline" className="mt-3" onClick={() => void latest.look()}>
          Try again
        </Button>
      )}
      <Noticed
        insights={insights.data}
        error={insights.error}
        books={books}
        onChange={insights.mutate}
      />
      <div className="mt-14 grid gap-x-16 gap-y-16 lg:grid-cols-[minmax(0,1fr)_21rem]">
        <div className="min-w-0">
          <Find
            search={search}
            books={books}
            book={chosen}
            searching={searching}
            onSearch={setSearch}
            onBook={setBook}
          />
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
                <section className="mb-16">
                  <h2 className="display text-title">The page you opened</h2>
                  <ul className="mt-6">
                    <JournalPage memory={linked.apart} status={whyClosed(linked.apart)} {...row} />
                  </ul>
                </section>
              )}
              {!pages.memories &&
                (pages.error ? (
                  <Problem message={messageOf(pages.error)} onRetry={() => void pages.refresh()} />
                ) : (
                  <Loading label="Opening these pages" />
                ))}
              {pages.memories?.length === 0 && !chosen && !reading.words && (
                <div className="max-w-[34rem]">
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
              {byMonth(pages.memories ?? []).map(({ month, memories: kept }) => (
                <section key={month} className="mb-16">
                  <h2 className="display text-title">{month}</h2>
                  <ul className="mt-6 space-y-12">
                    {kept.map((memory) => (
                      <JournalPage key={memory.id} memory={memory} {...row} />
                    ))}
                  </ul>
                </section>
              ))}
              <Older older={pages.older} label="Show older pages" />
            </>
          )}
        </div>
        <aside className="min-w-0 space-y-12">
          <section>
            <h2 className="display text-title">How you like your answers</h2>
            {!searching && (
              <Pinned pins={pins} onOrder={order}>
                {(memory) => <JournalPage key={memory.id} memory={memory} {...row} small />}
              </Pinned>
            )}
            {!searching && free.length > 0 && (
              <ul className="mt-6 space-y-8">
                {free.map((memory) => (
                  <JournalPage key={memory.id} memory={memory} {...row} small />
                ))}
              </ul>
            )}
            {!searching && <Older older={wishes.older} label="Show older requests" />}
            <Tell scopes={["all", "book"]} ready={wishBook !== ""} onTell={tell}>
              <BookOfWish value={wishBook} onChange={setWishBook} />
            </Tell>
          </section>
        </aside>
      </div>
      {!searching && closed.memories.length > 0 && (
        <details
          className="group mt-8"
          open={closed.memories.some(({ id }) => id === linked.id) || undefined}
        >
          <summary className="flex min-h-11 w-fit cursor-pointer list-none items-center gap-2 [&::-webkit-details-marker]:hidden">
            <span className="display text-title">Set aside</span>
            <span className="text-soft tabular-nums">
              {closed.memories.length}
              {closed.older.any && "+"}
            </span>
            <DownIcon className="size-5 transition-transform duration-300 group-open:rotate-180" />
          </summary>
          <p className="text-soft mt-2 max-w-[56ch] text-pretty">
            Answers do not use these. Mitro keeps them so that the old version does not come back.
            You can use a page again that you took back.
          </p>
          <ul className="mt-8 max-w-[48rem] space-y-10">
            {closed.memories.map((memory) => (
              <JournalPage key={memory.id} memory={memory} status={whyClosed(memory)} {...row} />
            ))}
          </ul>
          <Older older={closed.older} label="Show older pages" />
        </details>
      )}
      <section className="mt-16">
        <h2 className="display text-title">Keep it with you</h2>
        <p className="text-soft mt-2 mb-4 max-w-[56ch] text-pretty">
          Your pages can also be files on your own device, with the links between them.
        </p>
        <SaveCopy />
      </section>

      <CorrectMemory
        key={correcting?.id}
        memory={correcting}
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
        title="Delete this page?"
        keep="Keep page"
        action="Delete page"
        onClose={() => setDeleting(null)}
        onDelete={async () => {
          const memory = deleting!;
          setDeleting(null);
          const beside = besideOf(memory.id);
          if (await change(() => deleteMemory(memory), "Deleted the page")) focusOn(beside);
        }}
      >
        This deletes what Mitro remembers here, and its earlier versions. The question or note
        behind it stays in History, and Mitro does not learn from it again. You cannot undo it.
      </ConfirmDelete>
    </>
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
  row: Omit<ComponentProps<typeof JournalPage>, "memory">;
}) {
  const count = found.memories?.length;
  return (
    <section aria-label="Pages that were found">
      <p role="status" className="text-soft">
        {count === undefined
          ? !found.error && "Searching…"
          : count
            ? `${count}${found.older.any ? "+" : ""} ${count === 1 ? "page has" : "pages have"} these words`
            : "No page has these words. Try fewer words, or clear the search."}
      </p>
      {!found.memories && found.error && (
        <Problem message={messageOf(found.error)} onRetry={() => void found.refresh()} />
      )}
      <ul className="mt-8 space-y-12">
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
      <Older older={found.older} label="Show older pages" />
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

/**
 * The words of the reader. The margin says when and in which book, and it opens the source and
 * everything that the reader can do with the page.
 */
function JournalPage({
  memory,
  status,
  query,
  books,
  links,
  wanted,
  small = false,
  onCorrect,
  onConnect,
  onUnlink,
  onFollow,
  onStop,
  onRestore,
  onWiden,
  onPin,
  onDelete,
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
  /** The margin already holds something else, so what belongs here comes under the words. */
  small?: boolean;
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
}) {
  const [asked, setAsked] = useState<boolean | null>(null);
  const why = useId();
  const open = asked ?? memory.id === wanted;
  const said = ownWords(memory);
  const book = books.get(memory.book_id ?? "") ?? memory.book_title;
  const found = query ? foundIn(memory, query) : null;
  const about = [
    status,
    memory.kind === "preference" ? whereOf(memory, book) : book,
    found?.event?.chapter_title,
    found?.event && date.format(new Date(found.event.created_at)),
  ].filter(Boolean);
  return (
    <li
      id={memory.id}
      className={`py-5 ${small ? "" : "grid gap-3 md:grid-cols-[minmax(0,1fr)_minmax(13rem,0.75fr)] lg:gap-6"} ${memory.id === wanted ? "found" : ""}`}
    >
      <p
        lang={languageOf(found ? found.pieces.join("") : said)}
        className={`font-book text-pretty break-words ${small ? "text-lg" : "text-[1.375rem] leading-relaxed"} ${status ? "text-soft" : ""}`}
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
      <div className="min-w-0">
        {!small && (
          <time dateTime={memory.updated_at} className="text-sand-text text-small">
            {short.format(new Date(memory.updated_at))}
          </time>
        )}
        {about.length > 0 && <p className="text-soft text-small mt-1">{about.join(", ")}</p>}
        <div className="text-small mt-1 flex flex-wrap gap-x-5">
          <button
            type="button"
            aria-expanded={open}
            aria-controls={why}
            onClick={() => setAsked(!open)}
            className="flex min-h-11 items-center gap-1 font-medium max-sm:w-full"
          >
            Source and changes
            <DownIcon
              className={`size-4 transition-transform duration-300 ${open ? "rotate-180" : ""}`}
            />
          </button>
          {!status && (
            <>
              <Act label={`Correct: ${memory.text}`} onClick={() => onCorrect(memory)}>
                Correct
              </Act>
              {memory.kind !== "preference" && (
                <Act label={`Link: ${memory.text}`} onClick={() => onConnect(memory)}>
                  Link
                </Act>
              )}
              {canPin(memory) && (
                <Act
                  label={`${memory.pin ? "Unpin" : "Pin"}: ${memory.text}`}
                  onClick={() => onPin(memory)}
                >
                  {memory.pin ? "Unpin" : "Pin"}
                </Act>
              )}
              {memory.kind === "preference" && memory.book_id && (
                <Act label={`Use in every book: ${memory.text}`} onClick={() => onWiden(memory)}>
                  Use in every book
                </Act>
              )}
              <Act label={`Stop using: ${memory.text}`} onClick={() => onStop(memory)}>
                Stop using
              </Act>
            </>
          )}
          {memory.status === "retracted" && (
            <Act label={`Use again: ${memory.text}`} onClick={() => onRestore(memory)}>
              Use again
            </Act>
          )}
          <Act label={`Delete: ${memory.text}`} onClick={() => onDelete(memory)}>
            Delete
          </Act>
        </div>
        {!status && links.has(memory.id) && (
          <ul aria-label="Linked pages" className="border-rule mt-2 space-y-4 border-l-2 pl-4">
            {links.get(memory.id)!.map((one) => (
              <li key={one.link.id} className="text-small">
                <p className="font-medium break-words">{nameOf(one.link)}</p>
                <p
                  lang={languageOf(ownWords(one.other))}
                  className="font-book mt-1 line-clamp-3 text-lg break-words"
                >
                  <a href={`#${one.other.id}`} className="link" onClick={onFollow}>
                    {ownWords(one.other)}
                  </a>
                </p>
                <p className="text-soft mt-1">
                  {books.get(one.other.book_id ?? "") ?? one.other.book_title}
                </p>
                <Act label={`Remove link: ${one.other.text}`} onClick={() => onUnlink(one, memory)}>
                  Remove link
                </Act>
              </li>
            ))}
          </ul>
        )}
        <div id={why} hidden={!open}>
          <ul className="bg-wash rise mt-2 space-y-5 rounded-xl p-5">
            {memory.saved && (
              <li className="text-soft text-small">You saved these words yourself.</li>
            )}
            {said !== memory.text && (
              <li>
                <p className="text-soft text-small">What Mitro understood. It can be wrong.</p>
                <p lang="en" className="mt-1">
                  {memory.text}
                </p>
              </li>
            )}
            {memory.evidence.map((event) => (
              <li key={event.event_id}>
                <Proof event={event} />
              </li>
            ))}
            {open && (memory.supersedes_id || memory.status === "superseded") && (
              <li className="space-y-3">
                <p className="text-soft text-small">How this changed</p>
                <Changes memory={memory} />
              </li>
            )}
          </ul>
        </div>
      </div>
    </li>
  );
}

function Act({
  label,
  onClick,
  children,
}: {
  label: string;
  onClick: () => void;
  children: string;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      className="text-soft hover:text-voice min-h-11 min-w-8 text-left transition-colors"
    >
      {children}
    </button>
  );
}

/** The wishes that go into every answer, in the order of the reader, and the space for them. */
function Pinned({
  pins: { pinned, used },
  onOrder,
  children,
}: {
  pins: ReturnType<typeof pinsOf>;
  onOrder: (next: Memory[], done: string) => Promise<boolean>;
  children: (memory: Memory) => ReactNode;
}) {
  return (
    <section aria-label="Pinned" className="bg-wash mt-6 rounded-xl p-5">
      <h3 className="font-medium">Pinned for every answer</h3>
      <p className="text-soft text-small mt-1 text-pretty">
        {pinned.length
          ? "Mitro uses these each time, whatever the question is. The first one counts most."
          : "Pin a wish, and Mitro uses it each time, whatever the question is. Mitro never pins one itself."}
      </p>
      <p className="text-soft text-small mt-1 tabular-nums">
        {pinned.length} of {MOST_PINS} wishes, {used} of {PIN_CHARACTERS} characters
      </p>
      {pinned.length > 0 && (
        <ol className="mt-5 space-y-6">
          {pinned.map((memory, index) => (
            <li key={memory.id}>
              <ul>{children(memory)}</ul>
              {pinned.length > 1 && (
                <div className="text-small flex gap-x-5">
                  {index > 0 && (
                    <Act
                      label={`Move up: ${memory.text}`}
                      onClick={() => void onOrder(moved(pinned, index, -1), "The order is saved")}
                    >
                      Move up
                    </Act>
                  )}
                  {index < pinned.length - 1 && (
                    <Act
                      label={`Move down: ${memory.text}`}
                      onClick={() => void onOrder(moved(pinned, index, 1), "The order is saved")}
                    >
                      Move down
                    </Act>
                  )}
                </div>
              )}
            </li>
          ))}
        </ol>
      )}
    </section>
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
