"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { toast } from "sonner";
import useSWR, { useSWRConfig } from "swr";

import { ConfirmDelete } from "@/components/confirm-delete";
import { CorrectMemory } from "@/components/correct-memory";
import { DownIcon } from "@/components/icons";
import { Loading, Problem } from "@/components/loading";
import { Proof } from "@/components/proof";
import { SaidView } from "@/components/said";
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
import { ApiError, messageOf, send } from "@/lib/api";
import { focusOn } from "@/lib/focus";
import { otherPlaces } from "@/lib/insights";
import { languageOf } from "@/lib/languages";
import { correctMemory, deleteMemory, restoreMemory, stopMemory } from "@/lib/memory-actions";
import type { Evidence, Language, Memory, UsedMemory } from "@/lib/types";

type Change = { used: UsedMemory } & (
  { what: "corrected"; into: string } | { what: "stopped" | "deleted" }
);
/** The lists on the page that can hold the old memory. The dialog asks for its own memory itself. */
const OLD = /^\/(memories(\?|\/books)|companion|insights|books\/[^/]+\/questions)/;
const idOf = (used: UsedMemory) => used.memory_id ?? used.event_id;

/**
 * What Mitro knows from the reader, apart from the book and from its own words. Each of them opens,
 * and the reader can change it without leaving the page.
 */
export function FromMemory({
  memories,
  language,
  title,
  onChanged,
}: {
  memories: UsedMemory[];
  language: Language;
  /** The heading, when it is not an answer that used them. */
  title?: string;
  /** Other answers on the page can show the same memory. */
  onChanged?: () => void;
}) {
  const { mutate } = useSWRConfig();
  const [open, setOpen] = useState<UsedMemory | null>(null);
  // The server leaves a memory out of the answer after a change. The reader still sees what it was.
  const [changes, setChanges] = useState<Change[]>([]);
  const list = useRef<HTMLUListElement>(null);
  // The entry keeps the focus, also when its link became a sentence. The sentence must stand there
  // first: on a busy device that takes more than one frame.
  const back = useRef("");
  useEffect(() => {
    if (!back.current) return;
    focusOn(list.current?.querySelector<HTMLElement>(`[data-used="${back.current}"]`));
    back.current = "";
  }, [changes]);
  const changed = new Map(changes.map((change) => [idOf(change.used), change]));
  const all = [
    ...memories,
    ...changes.map(({ used }) => used).filter((u) => !memories.some((m) => idOf(m) === idOf(u))),
  ];
  const notes = all.filter((memory) => memory.note);
  const wishes = all.filter((memory) => !memory.note && memory.kind === "preference");
  if (!notes.length && !wishes.length) return null;

  function refresh() {
    void mutate((key) => typeof key === "string" && OLD.test(key));
    onChanged?.();
  }
  function done(change: Change) {
    setChanges((now) => [...now.filter((c) => idOf(c.used) !== idOf(change.used)), change]);
    setOpen(null);
    back.current = idOf(change.used);
    refresh();
  }
  async function undo(used: UsedMemory) {
    try {
      await restoreMemory(idOf(used));
    } catch (error) {
      toast.error(messageOf(error));
      return;
    }
    setChanges((now) => now.filter((change) => change.used !== used));
    back.current = idOf(used);
    refresh();
  }

  return (
    <div className="mt-6">
      <h3 className="text-soft text-small">
        {title ?? (notes.length > 0 ? "From your earlier reading" : "The way you asked for")}
      </h3>
      <ul ref={list} className="mt-1 space-y-2">
        {[...notes, ...wishes].map((used) => {
          const id = idOf(used);
          const change = changed.get(id);
          return (
            // Two notes of the reader can stand behind one memory.
            <li key={used.kind === "own_words" ? used.event_id : id}>
              {change ? (
                <p data-used={id} className="text-soft outline-none">
                  {change.what === "corrected" && (
                    <>
                      You corrected this. Mitro uses{" "}
                      <Link href={`/memory#${change.into}`} className="link">
                        your version
                      </Link>{" "}
                      from now on.
                    </>
                  )}
                  {change.what === "stopped" && (
                    <>
                      Mitro does not use this now.{" "}
                      <button type="button" className="link tap" onClick={() => void undo(used)}>
                        Undo
                      </button>
                    </>
                  )}
                  {change.what === "deleted" && "You deleted this."}
                </p>
              ) : (
                <button
                  type="button"
                  data-used={id}
                  aria-haspopup="dialog"
                  lang={used.note ? language : languageOf(used.text)}
                  className="link text-left"
                  onClick={() => setOpen(used)}
                >
                  {used.note ?? `You asked: ${used.text}`}
                </button>
              )}
              {used.kind === "own_words" && !change && (
                <p className="text-soft text-small">
                  {[
                    new Date(used.created_at).toLocaleDateString("en-IN", {
                      day: "numeric",
                      month: "long",
                      year: "numeric",
                    }),
                    used.chapter_title,
                  ]
                    .filter(Boolean)
                    .join(", ")}
                </p>
              )}
              {!change && used.earlier && (
                <div className="border-rule mt-3 mb-4 border-l-2 pl-4">
                  <SaidView said={used.earlier} label="Before" />
                </div>
              )}
              {!change && <SameIdea used={used} />}
            </li>
          );
        })}
      </ul>
      {open &&
        (open.memory_id === null ? (
          <OwnWords
            key={open.event_id}
            used={open}
            onClose={() => setOpen(null)}
            onDeleted={() => done({ used: open, what: "deleted" })}
          />
        ) : (
          <MemoryDetails
            key={open.memory_id}
            id={open.memory_id}
            onClose={() => setOpen(null)}
            onCorrected={(into) => done({ used: open, what: "corrected", into })}
            onStopped={() => done({ used: open, what: "stopped" })}
            onDeleted={() => done({ used: open, what: "deleted" })}
          />
        ))}
    </div>
  );
}

/** A small line under a memory. It opens the other places of the same idea. */
function SameIdea({ used }: { used: UsedMemory }) {
  const [open, setOpen] = useState(false);
  const list = useId();
  const places = otherPlaces(used);
  if (!places.length) return null;
  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={list}
        onClick={() => setOpen(!open)}
        className="text-soft hover:text-voice text-small flex min-h-11 items-center gap-1 text-left transition-colors"
      >
        The same idea in {places.length === 1 ? "one other place" : `${places.length} other places`}
        <DownIcon
          className={`size-4 shrink-0 transition-transform duration-300 ${open ? "rotate-180" : ""}`}
        />
      </button>
      <div id={list} hidden={!open} className="bg-wash mt-1 mb-4 rounded-xl p-5">
        <p className="text-small font-medium">Why Mitro put these together</p>
        <p lang={languageOf(used.thread!.reason)} className="text-small mt-1 text-pretty">
          {used.thread!.reason}
        </p>
        <ul className="mt-5 space-y-5">
          {places.map((said) => (
            <li key={said.memory_id}>
              <SaidView said={said} />
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

/** One memory with its proof, and the same actions as in the Journal. */
function MemoryDetails({
  id,
  onClose,
  onCorrected,
  onStopped,
  onDeleted,
}: {
  id: string;
  onClose: () => void;
  onCorrected: (into: string) => void;
  onStopped: () => void;
  onDeleted: () => void;
}) {
  const { data: memory, error, mutate } = useSWR<Memory>(`/memories/${id}`);
  const [step, setStep] = useState<"look" | "correct" | "delete">("look");
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<unknown>, then: () => void) {
    setBusy(true);
    try {
      await action();
      then();
    } catch (problem) {
      toast.error(messageOf(problem));
      setBusy(false);
      setStep("look");
      void mutate(); // Another window can have changed it.
    }
  }

  if (memory && step === "correct")
    return (
      <CorrectMemory
        memory={memory}
        onClose={() => setStep("look")}
        onSave={async (text, key) => {
          try {
            const made = await correctMemory(id, text, key);
            onCorrected(made);
            return made;
          } catch (problem) {
            toast.error(messageOf(problem));
            return null;
          }
        }}
      />
    );
  if (memory && step === "delete")
    return (
      <ConfirmDelete
        open
        title="Delete this page?"
        keep="Keep page"
        action="Delete page"
        onClose={() => setStep("look")}
        onDelete={() => void run(() => deleteMemory(memory), onDeleted)}
      >
        This deletes what Mitro remembers here, and its earlier versions. The question or note
        behind it stays in History, and Mitro does not learn from it again. You cannot undo it.
      </ConfirmDelete>
    );
  const gone = error instanceof ApiError && error.status === 404;
  return (
    <Dialog open onOpenChange={(next) => !next && !busy && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>What Mitro used</DialogTitle>
          <DialogDescription>
            {gone
              ? "This page was deleted, so Mitro no longer has it."
              : "This answer used what you said before."}
          </DialogDescription>
        </DialogHeader>
        {!memory && !error && <Loading label="Opening this page" />}
        {error && !gone && <Problem message={messageOf(error)} onRetry={() => void mutate()} />}
        {memory && (
          <ul className="space-y-5">
            <li>
              <p className="text-soft text-small">
                {memory.saved
                  ? "You saved these words yourself."
                  : "What Mitro understood. It can be wrong."}
              </p>
              <p lang={languageOf(memory.text)} className="mt-1 break-words">
                {memory.text}
              </p>
            </li>
            {memory.evidence.map((event) => (
              <li key={event.event_id}>
                <Proof event={event} onPlace={onClose} />
              </li>
            ))}
          </ul>
        )}
        {memory && memory.status !== "active" && (
          <p className="text-soft">Mitro does not use this now.</p>
        )}
        {memory?.status === "active" && (
          <div>
            <div className="flex flex-wrap gap-3">
              <Button onClick={() => setStep("correct")} disabled={busy}>
                Correct this
              </Button>
              <Button
                variant="outline"
                disabled={busy}
                onClick={() => void run(() => stopMemory(id), onStopped)}
              >
                Stop using
              </Button>
              <Button variant="outline" disabled={busy} onClick={() => setStep("delete")}>
                Delete
              </Button>
            </div>
            <p className="text-soft text-small mt-3 text-pretty">
              “Stop using” keeps the page in your journal, and answers do not use it. The answer
              here does not change.
            </p>
          </div>
        )}
        <DialogFooter>
          <DialogClose render={<Button variant="quiet" />}>Close</DialogClose>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Words of the reader that are no memory. They live in History, so only a deletion fits them. */
function OwnWords({
  used,
  onClose,
  onDeleted,
}: {
  used: UsedMemory & { memory_id: null };
  onClose: () => void;
  onDeleted: () => void;
}) {
  const [sure, setSure] = useState(false);
  const event: Evidence = { ...used, words: used.text };
  // A highlight and its note live in the book, and a correction in the Journal.
  const alone = ["QUESTION_ASKED", "REFLECTION_RECORDED", "PREFERENCE_STATED"].includes(used.type);
  if (sure)
    return (
      <ConfirmDelete
        open
        title="Delete these words?"
        keep="Keep them"
        action="Delete them"
        onClose={() => setSure(false)}
        onDelete={async () => {
          try {
            await send("DELETE", `/events/${used.event_id}`);
            onDeleted();
          } catch (problem) {
            toast.error(messageOf(problem));
            setSure(false);
          }
        }}
      >
        This deletes what you {used.type === "QUESTION_ASKED" ? "asked, with its answer," : "wrote"}{" "}
        from History, and what Mitro remembers from it. You cannot undo it.
      </ConfirmDelete>
    );
  return (
    <Dialog open onOpenChange={(next) => !next && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Your own words</DialogTitle>
          <DialogDescription>
            They are in your History, as you wrote them. Mitro made no memory from them.
          </DialogDescription>
        </DialogHeader>
        <div>
          <Proof event={event} onPlace={onClose} />
        </div>
        <DialogFooter>
          <DialogClose render={<Button variant="quiet" />}>Close</DialogClose>
          {alone && (
            <Button variant="outline" onClick={() => setSure(true)}>
              Delete from History
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
