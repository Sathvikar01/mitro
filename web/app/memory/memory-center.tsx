"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useId, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import useSWR, { useSWRConfig } from "swr";

import { CorrectMemory, correctMemory } from "@/components/correct-memory";
import { DownIcon } from "@/components/icons";
import { Loading, Problem } from "@/components/loading";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { FIELD } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { messageOf, send } from "@/lib/api";
import { byMonth, inUse, languageOf, notInUse, ownWords, whatYouDid } from "@/lib/memory";
import type { Evidence, Memory } from "@/lib/types";

const date = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "long", year: "numeric" });
const short = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short" });

export function MemoryCenter() {
  const { data: memories, error, mutate } = useSWR<Memory[]>("/memories");
  const { mutate: refresh } = useSWRConfig();
  const [checking, setChecking] = useState<"yes" | "no" | "failed">("yes");
  const [correcting, setCorrecting] = useState<Memory | null>(null);
  const [deleting, setDeleting] = useState<Memory | null>(null);
  const [book, setBook] = useState("");
  const wanted = useWantedMemory(memories);

  const check = useRef(async () => {
    try {
      const found = await send<{ outcome: string }>("POST", "/memories/consolidation");
      if (found.outcome !== "idle") await mutate();
      setChecking(found.outcome === "failed" || found.outcome === "waiting" ? "failed" : "no");
    } catch {
      setChecking("failed");
    }
  });
  useEffect(() => {
    // The delay lets React's development double mount cancel the first request.
    const timer = setTimeout(() => void check.current(), 0);
    return () => clearTimeout(timer);
  }, []);

  const pages = useMemo(
    () => (memories ?? []).filter((m) => m.status === "active" && m.kind !== "preference"),
    [memories],
  );
  const books = useMemo(
    () => [...new Set(pages.flatMap((m) => (m.book_title ? [m.book_title] : [])))].sort(),
    [pages],
  );

  if (error && !memories) return <Problem message={messageOf(error)} onRetry={() => mutate()} />;
  if (!memories) return <Loading label="Opening your journal" />;

  async function change(run: () => Promise<unknown>, done: string): Promise<boolean> {
    try {
      await run();
      await mutate();
      void refresh("/history");
      toast(done);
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
      setChecking("yes");
      await check.current();
    }, "Mitro has your words");

  const row = {
    wanted,
    onCorrect: setCorrecting,
    onDelete: setDeleting,
    onStop: (memory: Memory) =>
      void change(
        () => send("POST", `/memories/${memory.id}/retraction`),
        "Mitro does not use this now",
      ),
  };
  const wishes = inUse(memories, "preference");
  const old = notInUse(memories);
  // A book can lose its last page here. Then the choice falls back to every book.
  const chosen = books.includes(book) ? book : "";
  const shown = chosen ? pages.filter((m) => m.book_title === chosen) : pages;
  return (
    <>
      <p role="status" className="text-soft text-small min-h-6">
        {checking === "yes" && "Looking at your latest reading…"}
        {checking === "failed" &&
          "Mitro could not look at your latest reading now. It tries again later."}
      </p>
      <div className="mt-6 grid gap-x-16 gap-y-16 lg:grid-cols-[minmax(0,1fr)_21rem]">
        <div className="min-w-0">
          {books.length > 1 && (
            <div className="mb-10 flex flex-wrap items-center gap-x-4 gap-y-2">
              <Label htmlFor="journal-book">Pages about</Label>
              <select
                id="journal-book"
                className={`${FIELD} h-11 max-w-[20rem] px-3`}
                value={chosen}
                onChange={(event) => setBook(event.target.value)}
              >
                <option value="">Every book</option>
                {books.map((title) => (
                  <option key={title}>{title}</option>
                ))}
              </select>
            </div>
          )}
          {pages.length === 0 && checking !== "yes" && (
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
          {byMonth(shown).map(({ month, memories: kept }) => (
            <section key={month} className="mb-16">
              <h2 className="display text-title">{month}</h2>
              <ul className="mt-6 space-y-12">
                {kept.map((memory) => (
                  <JournalPage key={memory.id} memory={memory} {...row} />
                ))}
              </ul>
            </section>
          ))}
        </div>
        <aside className="min-w-0 space-y-12">
          <section>
            <h2 className="display text-title">How you like your answers</h2>
            {wishes.length > 0 && (
              <ul className="mt-6 space-y-8">
                {wishes.map((memory) => (
                  <JournalPage key={memory.id} memory={memory} {...row} small />
                ))}
              </ul>
            )}
            <Tell onTell={tell} />
          </section>
        </aside>
      </div>
      {old.length > 0 && (
        <details
          className="group mt-8"
          open={old.some(({ memory }) => memory.id === wanted) || undefined}
        >
          <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 [&::-webkit-details-marker]:hidden">
            <span className="display text-title">Set aside</span>
            <span className="text-soft tabular-nums">{old.length}</span>
            <DownIcon className="size-5 transition-transform duration-300 group-open:rotate-180" />
          </summary>
          <p className="text-soft mt-2 max-w-[56ch] text-pretty">
            Answers do not use these. Mitro keeps them so that the old version does not come back.
          </p>
          <ul className="mt-8 max-w-[48rem] space-y-10">
            {old.map(({ memory, reason }) => (
              <JournalPage key={memory.id} memory={memory} status={reason} {...row} />
            ))}
          </ul>
        </details>
      )}
      <p className="text-soft mt-16">
        An experiment:{" "}
        <Link href="/connections" className="link">
          connections between your books
        </Link>
      </p>

      <CorrectMemory
        key={correcting?.id}
        remembered={correcting?.text ?? null}
        onClose={() => setCorrecting(null)}
        onSave={(text, key) =>
          change(() => correctMemory(correcting!.id, text, key), "Mitro now uses your version")
        }
      />
      <Dialog open={deleting !== null} onOpenChange={(open) => !open && setDeleting(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete this page?</DialogTitle>
            <DialogDescription>
              This deletes what Mitro remembers here, and its earlier versions. The question or note
              behind it stays in History, and Mitro does not learn from it again. You cannot undo
              it.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose render={<Button variant="outline" />}>Keep page</DialogClose>
            <Button
              variant="destructive"
              onClick={() => {
                const memory = deleting!;
                setDeleting(null);
                void change(() => send("DELETE", `/memories/${memory.id}`), "Deleted the page");
              }}
            >
              Delete page
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

/** The memory in the address, from a link in an answer. It opens and comes into view once. */
function useWantedMemory(memories: Memory[] | undefined): string | null {
  const [wanted, setWanted] = useState<string | null>(null);
  const looked = useRef(false);
  useEffect(() => {
    if (!memories || looked.current) return;
    looked.current = true;
    const id = window.location.hash.slice(1);
    if (!id) return;
    if (!memories.some((memory) => memory.id === id)) {
      toast("Mitro no longer has this page");
      return;
    }
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the address is outside React
    setWanted(id);
    requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView({ block: "center" }));
  }, [memories]);
  return wanted;
}

function JournalPage({
  memory,
  status,
  wanted,
  small = false,
  onCorrect,
  onStop,
  onDelete,
}: {
  memory: Memory;
  /** Why answers do not use it. */
  status?: string;
  wanted: string | null;
  small?: boolean;
  onCorrect: (memory: Memory) => void;
  onStop: (memory: Memory) => void;
  onDelete: (memory: Memory) => void;
}) {
  const [asked, setAsked] = useState<boolean | null>(null);
  const why = useId();
  const open = asked ?? memory.id === wanted;
  const said = ownWords(memory);
  return (
    <li
      id={memory.id}
      className={`rounded-lg ${small ? "" : "reveal grid gap-x-8 gap-y-1 sm:grid-cols-[4.5rem_minmax(0,1fr)]"} ${memory.id === wanted ? "found" : ""}`}
    >
      {!small && (
        <time dateTime={memory.updated_at} className="text-sand-text text-small sm:pt-2">
          {short.format(new Date(memory.updated_at))}
        </time>
      )}
      <div className="min-w-0">
        <p
          lang={languageOf(said)}
          className={`font-book text-pretty break-words ${small ? "text-lg" : "text-[1.375rem] leading-relaxed"} ${status ? "text-soft" : ""}`}
        >
          {said}
        </p>
        {said !== memory.text && (
          <p className="text-soft text-small mt-2">
            Mitro’s summary, which can be wrong: <span lang="en">{memory.text}</span>
          </p>
        )}
        {(status || (memory.book_title && !small)) && (
          <p className="text-soft text-small mt-2">
            {[status, memory.book_title].filter(Boolean).join(", ")}
          </p>
        )}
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
          <Act label={`Delete: ${memory.text}`} onClick={() => onDelete(memory)}>
            Delete
          </Act>
        </div>
        <div id={why} hidden={!open}>
          <ul className="bg-wash rise mt-2 space-y-5 rounded-xl p-5">
            {memory.evidence.map((event) => (
              <Proof key={event.event_id} event={event} />
            ))}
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
