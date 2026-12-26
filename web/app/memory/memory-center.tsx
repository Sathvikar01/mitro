"use client";

import { Ellipsis, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { type FormEvent, useEffect, useId, useRef, useState } from "react";
import { toast } from "sonner";
import useSWR, { useSWRConfig } from "swr";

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
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Textarea } from "@/components/ui/textarea";
import { messageOf, send } from "@/lib/api";
import { inUse, KINDS, languageOf, notInUse, ownWords, whatYouDid } from "@/lib/memory";
import type { Evidence, Memory } from "@/lib/types";

const day = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "long", year: "numeric" });
const on = (at: string) => day.format(new Date(at));

export function MemoryCenter() {
  const { data: memories, error, mutate } = useSWR<Memory[]>("/memories");
  const { mutate: refresh } = useSWRConfig();
  const [checking, setChecking] = useState<"yes" | "no" | "failed">("yes");
  const [correcting, setCorrecting] = useState<Memory | null>(null);
  const [deleting, setDeleting] = useState<Memory | null>(null);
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

  if (error && !memories) return <Problem message={messageOf(error)} onRetry={() => mutate()} />;
  if (!memories) return <Loading label="Opening your memories" />;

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
    }, "Serene has your words");

  const old = notInUse(memories);
  const row = { onCorrect: setCorrecting, onDelete: setDeleting, wanted };
  return (
    <>
      <h1 className="font-book text-4xl">Memory</h1>
      <p className="text-ink-soft mt-2 max-w-[56ch] text-pretty">
        What Serene remembers from your own words, to answer you better. You can correct or delete
        each memory.
      </p>
      <p className="mt-2">
        <Link href="/connections" className="text-peacock underline underline-offset-4">
          Connections between your books
        </Link>
      </p>
      <Tell onTell={tell} />
      <p role="status" className="text-ink-soft mt-6 min-h-6 text-[0.9375rem]">
        {checking === "yes" && (
          <>
            <LoaderCircle className="mr-2 inline size-4 animate-spin" aria-hidden />
            Looking at your latest reading…
          </>
        )}
        {checking === "failed" &&
          "Serene could not look at your latest reading now. It tries again later."}
      </p>

      {memories.length === 0 && checking !== "yes" && (
        <p className="mt-6 max-w-[56ch] text-pretty">
          Nothing here yet. Ask a question, write a note or save a reflection in{" "}
          <Link href="/library" className="text-peacock underline underline-offset-4">
            a book
          </Link>
          . Serene looks at your words when you leave the book.
        </p>
      )}
      {KINDS.map(({ id, name, about }) => {
        const kept = inUse(memories, id);
        if (kept.length === 0) return null;
        return (
          <section key={id} className="mt-8">
            <h2 className="font-book text-2xl">{name}</h2>
            <p className="text-ink-soft text-[0.9375rem]">{about}</p>
            <ul className="mt-2">
              {kept.map((memory) => (
                <Row
                  key={memory.id}
                  memory={memory}
                  status="In use"
                  {...row}
                  onStop={() =>
                    change(
                      () => send("POST", `/memories/${memory.id}/retraction`),
                      "Serene does not use this memory now",
                    )
                  }
                />
              ))}
            </ul>
          </section>
        );
      })}
      {old.length > 0 && (
        <details
          className="mt-12"
          open={old.some(({ memory }) => memory.id === wanted) || undefined}
        >
          <summary className="font-book cursor-pointer text-2xl">
            Not in use <span className="text-ink-soft tabular-nums">({old.length})</span>
          </summary>
          <p className="text-ink-soft mt-1 max-w-[56ch] text-[0.9375rem] text-pretty">
            Answers do not use these. Serene keeps them so that the old version does not come back.
          </p>
          <ul className="mt-2">
            {old.map(({ memory, reason }) => (
              <Row key={memory.id} memory={memory} status={reason} {...row} />
            ))}
          </ul>
        </details>
      )}

      <Correct
        key={correcting?.id}
        memory={correcting}
        onClose={() => setCorrecting(null)}
        onSave={(memory, text, key) =>
          change(
            () =>
              send("POST", `/memories/${memory.id}/correction`, {
                body: { text, idempotency_key: key },
              }),
            "Serene now uses your version",
          )
        }
      />
      <Dialog open={deleting !== null} onOpenChange={(open) => !open && setDeleting(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete this memory?</DialogTitle>
            <DialogDescription>
              This deletes the memory and its earlier versions. The question or note behind it stays
              in History, and Serene does not learn from it again. You cannot undo it.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose render={<Button variant="outline" />}>Keep memory</DialogClose>
            <Button
              variant="destructive"
              onClick={() => {
                const memory = deleting!;
                setDeleting(null);
                void change(() => send("DELETE", `/memories/${memory.id}`), "Deleted the memory");
              }}
            >
              Delete memory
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
      toast("This memory is deleted");
      return;
    }
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the address is outside React
    setWanted(id);
    requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView({ block: "center" }));
  }, [memories]);
  return wanted;
}

function Row({
  memory,
  status,
  wanted,
  onCorrect,
  onStop,
  onDelete,
}: {
  memory: Memory;
  status: string;
  wanted: string | null;
  onCorrect: (memory: Memory) => void;
  onStop?: () => void;
  onDelete: (memory: Memory) => void;
}) {
  const [asked, setAsked] = useState<boolean | null>(null);
  const why = useId();
  const open = asked ?? memory.id === wanted;
  const active = memory.status === "active";
  const said = ownWords(memory);
  return (
    <li
      id={memory.id}
      className={`grid grid-cols-[1fr_auto] gap-x-4 rounded-md py-4 ${memory.id === wanted ? "found" : ""}`}
    >
      <div className="min-w-0">
        <p
          lang={languageOf(said)}
          className={`font-book line-clamp-5 text-[1.1875rem] leading-relaxed ${active ? "text-peacock" : "text-ink-soft"}`}
        >
          {said}
        </p>
        {said !== memory.text && (
          <p className="text-ink-soft mt-1">
            Serene’s summary, which can be wrong: <span lang="en">{memory.text}</span>
          </p>
        )}
        <p className="text-ink-soft mt-1 text-[0.9375rem]">
          {[status, memory.book_title, on(memory.updated_at)].filter(Boolean).join(" · ")}
        </p>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={why}
          onClick={() => setAsked(!open)}
          className="hover:text-peacock mt-1 py-1 underline underline-offset-4"
        >
          Why do you remember this?
        </button>
        <div id={why} hidden={!open}>
          <ul className="bg-page mt-2 space-y-4 rounded-lg px-5 py-4">
            {memory.evidence.map((event) => (
              <Proof key={event.event_id} event={event} />
            ))}
          </ul>
        </div>
      </div>
      <DropdownMenu>
        <DropdownMenuTrigger
          render={
            <Button
              variant="ghost"
              size="icon"
              aria-label={`Change this memory: ${memory.text}`}
              className="text-ink-soft"
            />
          }
        >
          <Ellipsis />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-44">
          {active && (
            <>
              <DropdownMenuItem className="py-2 text-base" onClick={() => onCorrect(memory)}>
                Correct
              </DropdownMenuItem>
              <DropdownMenuItem className="py-2 text-base" onClick={onStop}>
                Stop using
              </DropdownMenuItem>
            </>
          )}
          <DropdownMenuItem
            variant="destructive"
            className="py-2 text-base"
            onClick={() => onDelete(memory)}
          >
            Delete
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </li>
  );
}

/** The reader's own words, and the words of the book that they are about. */
function Proof({ event }: { event: Evidence }) {
  const place = [event.book_title, event.chapter_title].filter(Boolean).join(", ");
  return (
    <li>
      <p className="text-ink-soft text-[0.9375rem]">
        {whatYouDid(event)}, {on(event.created_at)}
      </p>
      {event.words && (
        <p lang={languageOf(event.words)} className="mt-1 break-words">
          {event.words}
        </p>
      )}
      {event.about && (
        <p lang="en" className="font-book mt-1">
          <mark className="mark cursor-auto">{event.about}</mark>
        </p>
      )}
      {place && event.book_id && (
        <Link
          href={`/read/${event.book_id}${event.seq ? `?at=${event.seq}` : ""}`}
          className="text-ink-soft hover:text-peacock mt-1 inline-block underline decoration-transparent underline-offset-4 hover:decoration-current"
        >
          {place}
        </Link>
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
    <form onSubmit={submit} className="bg-page mt-6 rounded-lg p-5">
      <label htmlFor="tell" className="block">
        Tell Serene how you like your answers
      </label>
      <div className="mt-2 flex flex-col gap-3 sm:flex-row sm:items-end">
        <Textarea
          id="tell"
          value={text}
          rows={2}
          maxLength={300}
          placeholder="Short answers, with examples from daily life"
          onChange={(event) => setText(event.target.value)}
          className="min-h-16 flex-1 text-base md:text-base"
        />
        <Button
          type="submit"
          variant="outline"
          size="lg"
          disabled={saving || text.trim().length < 3}
        >
          Remember this
        </Button>
      </div>
    </form>
  );
}

function Correct({
  memory,
  onClose,
  onSave,
}: {
  memory: Memory | null;
  onClose: () => void;
  onSave: (memory: Memory, text: string, key: string) => Promise<boolean>;
}) {
  const [text, setText] = useState("");
  const [saving, setSaving] = useState(false);
  const [key] = useState(() => crypto.randomUUID()); // One key for each opened correction.
  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    if (await onSave(memory!, text.trim(), key)) onClose();
    else setSaving(false);
  }
  return (
    <Dialog open={memory !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={submit} className="contents">
          <DialogHeader>
            <DialogTitle>Correct this memory</DialogTitle>
            <DialogDescription>
              Serene remembers: “{memory?.text}” Your version replaces it.
            </DialogDescription>
          </DialogHeader>
          <Textarea
            value={text}
            rows={3}
            maxLength={400}
            autoFocus
            aria-label="Your version"
            placeholder="In any language, in your own words"
            onChange={(event) => setText(event.target.value)}
            className="min-h-24 text-base md:text-base"
          />
          <DialogFooter>
            <DialogClose render={<Button type="button" variant="outline" />}>Cancel</DialogClose>
            <Button type="submit" disabled={saving || text.trim().length < 3}>
              Save my version
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
