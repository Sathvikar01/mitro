"use client";

import Link from "next/link";
import {
  type ComponentProps,
  type FormEvent,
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

import { ConfirmDelete } from "@/components/confirm-delete";
import { CorrectMemory, correctMemory } from "@/components/correct-memory";
import { DownIcon } from "@/components/icons";
import { Loading, Problem } from "@/components/loading";
import { Older } from "@/components/older";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, messageOf, send } from "@/lib/api";
import { bookNames } from "@/lib/books";
import { besideOf, focusOn } from "@/lib/focus";
import { languageOf } from "@/lib/languages";
import { byMonth, foundIn, ownWords, readingOf, whatYouDid, whyClosed } from "@/lib/memory";
import type { Edition, Evidence, Memory } from "@/lib/types";
import { useLatestReading } from "@/lib/use-latest-reading";
import { useMemories } from "@/lib/use-memories";

import { Find, NO_SEARCH, type Search } from "./find";

const date = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "long", year: "numeric" });
const short = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short" });

/** `about`: the id of the book from which the reader comes. */
export function MemoryCenter({ about }: { about: string }) {
  const { data: editions, mutate: refreshBooks } = useSWR<Edition[]>("/memories/books");
  const [correcting, setCorrecting] = useState<Memory | null>(null);
  const [deleting, setDeleting] = useState<Memory | null>(null);
  const [book, setBook] = useState(about);
  const books = useMemo(() => bookNames(editions ?? []), [editions]);
  // A book can lose its last page here. Then the choice falls back to every book.
  const chosen = books.has(book) ? book : "";
  const pages = useMemories({ part: "pages", book_id: chosen });
  const wishes = useMemories({ part: "wishes" });
  const closed = useMemories({ part: "closed" });
  const linked = useLinkedMemory([pages.memories, wishes.memories, closed.memories]);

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
      await Promise.all([refreshBooks(), ...lists.map((list) => list.refresh())]);
    };
  });

  const latest = useLatestReading(refresh);
  const reading = readingOf(latest.outcome);

  const error = wishes.error ?? closed.error ?? pages.error;
  if (!wishes.memories || !closed.memories) {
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
      return false;
    }
  }
  const tell = (value: string) =>
    change(async () => {
      await send("POST", "/statements", {
        body: {
          statement: { event_type: "PREFERENCE_STATED", preference: "in_own_words", value },
          idempotency_key: crypto.randomUUID(),
        },
      });
      await latest.look();
    }, "Mitro has your words");

  async function restore({ id }: Memory) {
    const run = () => send("POST", `/memories/${id}/restoration`);
    if (!(await change(run, "Mitro uses this again"))) return;
    // The next frame has the page in its new list.
    requestAnimationFrame(() => focusOn(document.getElementById(id)));
  }
  async function stop(memory: Memory) {
    const beside = besideOf(memory.id);
    const run = () => send("POST", `/memories/${memory.id}/retraction`);
    if (await change(run, "Mitro does not use this now", () => void restore(memory)))
      focusOn(beside);
  }

  const row = {
    wanted: linked.id,
    books,
    onCorrect: setCorrecting,
    onDelete: setDeleting,
    onStop: (memory: Memory) => void stop(memory),
    onRestore: (memory: Memory) => void restore(memory),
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
      <div className="mt-6 grid gap-x-16 gap-y-16 lg:grid-cols-[minmax(0,1fr)_21rem]">
        <div className="min-w-0">
          <Find
            search={search}
            books={books}
            book={chosen}
            searching={searching}
            onSearch={setSearch}
            onBook={setBook}
          />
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
            {!searching && wishes.memories.length > 0 && (
              <ul className="mt-6 space-y-8">
                {wishes.memories.map((memory) => (
                  <JournalPage key={memory.id} memory={memory} {...row} small />
                ))}
              </ul>
            )}
            {!searching && <Older older={wishes.older} label="Show older requests" />}
            <Tell onTell={tell} />
          </section>
        </aside>
      </div>
      {!searching && closed.memories.length > 0 && (
        <details
          className="group mt-8"
          open={closed.memories.some(({ id }) => id === linked.id) || undefined}
        >
          <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 [&::-webkit-details-marker]:hidden">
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
      <p className="text-soft mt-16">
        An experiment:{" "}
        <Link href="/connections" className="link">
          the same situation in two of your books
        </Link>
      </p>

      <CorrectMemory
        key={correcting?.id}
        memory={correcting}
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
      <ConfirmDelete
        open={deleting !== null}
        title="Delete this page?"
        keep="Keep page"
        action="Delete page"
        onClose={() => setDeleting(null)}
        onDelete={async () => {
          const { id, status } = deleting!;
          setDeleting(null);
          const beside = besideOf(id);
          // In use: a version that Mitro put in its place a moment ago has to go too.
          const path = `/memories/${id}${status === "active" ? "?in_use=true" : ""}`;
          if (await change(() => send("DELETE", path), "Deleted the page")) focusOn(beside);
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

function JournalPage({
  memory,
  status,
  query,
  books,
  wanted,
  small = false,
  onCorrect,
  onStop,
  onRestore,
  onDelete,
}: {
  memory: Memory;
  /** Why answers do not use it. */
  status?: string;
  /** The words of a search. The page then shows where they stand. */
  query?: string;
  /** The names of the books, in which two editions differ. */
  books: Map<string, string>;
  wanted: string | null;
  small?: boolean;
  onCorrect: (memory: Memory) => void;
  onStop: (memory: Memory) => void;
  onRestore: (memory: Memory) => void;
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
    !small && book,
    found?.event?.chapter_title,
    found?.event && date.format(new Date(found.event.created_at)),
  ].filter(Boolean);
  return (
    <li
      id={memory.id}
      className={`rounded-lg ${small ? "" : "grid gap-x-8 gap-y-1 sm:grid-cols-[4.5rem_minmax(0,1fr)]"} ${memory.id === wanted ? "found" : ""}`}
    >
      {!small && (
        <time dateTime={memory.updated_at} className="text-sand-text text-small sm:pt-2">
          {short.format(new Date(memory.updated_at))}
        </time>
      )}
      <div className="min-w-0">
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
        {about.length > 0 && <p className="text-soft text-small mt-2">{about.join(", ")}</p>}
        <div className="text-small mt-1 flex flex-wrap gap-x-5">
          <button
            type="button"
            aria-expanded={open}
            aria-controls={why}
            onClick={() => setAsked(!open)}
            className="flex min-h-11 items-center gap-1 font-medium max-sm:w-full"
          >
            Where this comes from
            <DownIcon
              className={`size-4 transition-transform duration-300 ${open ? "rotate-180" : ""}`}
            />
          </button>
          {!status && (
            <>
              <Act label={`Correct: ${memory.text}`} onClick={() => onCorrect(memory)}>
                Correct
              </Act>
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
        <div id={why} hidden={!open}>
          <ul className="bg-wash rise mt-2 space-y-5 rounded-xl p-5">
            {said !== memory.text && (
              <li>
                <p className="text-soft text-small">What Mitro understood. It can be wrong.</p>
                <p lang="en" className="mt-1">
                  {memory.text}
                </p>
              </li>
            )}
            {memory.evidence.map((event) => (
              <Proof key={event.event_id} event={event} />
            ))}
            {memory.supersedes_id && (
              <li className="text-small">
                <a href={`#${memory.supersedes_id}`} className="link">
                  See the version before this one
                </a>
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
      className="text-soft hover:text-voice min-h-11 transition-colors"
    >
      {children}
    </button>
  );
}

/** The reader's own words, and the words of the book that they are about. */
function Proof({ event }: { event: Evidence }) {
  const place = [event.book_title, event.chapter_title].filter(Boolean).join(", ");
  return (
    <li>
      <p className="text-soft text-small">
        {whatYouDid(event)}, {date.format(new Date(event.created_at))}
      </p>
      {event.words && (
        <p lang={languageOf(event.words)} className="mt-1 break-words">
          {event.words}
        </p>
      )}
      {event.about && (
        <p lang="en" className="font-book mt-2 text-lg">
          <mark className="mark">{event.about}</mark>
        </p>
      )}
      {place && event.book_id && (
        <p className="text-small mt-2">
          <Link
            href={`/read/${event.book_id}${event.seq ? `?at=${event.seq}` : ""}`}
            className="link"
          >
            {place}
          </Link>
        </p>
      )}
    </li>
  );
}

function Tell({ onTell }: { onTell: (words: string) => Promise<boolean> }) {
  const [text, setText] = useState("");
  const [saving, setSaving] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    if (await onTell(text.trim())) setText("");
    setSaving(false);
  }
  return (
    <form onSubmit={submit} className="mt-6">
      <Label htmlFor="tell">Tell Mitro in your own words</Label>
      <Textarea
        id="tell"
        value={text}
        rows={3}
        maxLength={300}
        placeholder="Short answers, with examples from daily life"
        onChange={(event) => setText(event.target.value)}
        className="mt-2"
      />
      <Button
        type="submit"
        variant="outline"
        className="mt-3"
        disabled={saving || text.trim().length < 3}
      >
        Remember this
      </Button>
    </form>
  );
}
