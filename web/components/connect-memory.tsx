"use client";

import { type FormEvent, useDeferredValue, useEffect, useId, useRef, useState } from "react";
import useSWR from "swr";

import { Problem } from "@/components/loading";
import { Older } from "@/components/older";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { messageOf } from "@/lib/api";
import { focusOn } from "@/lib/focus";
import { languageOf } from "@/lib/languages";
import { type Linked, LONGEST_NAME, nameOf, RELATIONS } from "@/lib/links";
import { ownWords } from "@/lib/memory";
import type { Memory, Relation } from "@/lib/types";
import { useMemories } from "@/lib/use-memories";

type Props = {
  /** The names of the books, in which two editions differ. */
  books: Map<string, string>;
  /** The links that this page has now. */
  links: Linked[];
  onClose: () => void;
  onSave: (other: Memory, relation: Relation, name: string | null) => Promise<boolean>;
  /** The reader does not want this hint again. */
  onHide: (other: Memory) => Promise<boolean>;
};

/** The reader links one page of the journal with another, and says how the two belong together. */
export function ConnectMemory({ memory, ...props }: Props & { memory: Memory | null }) {
  // The words stay while the dialog fades out.
  const [shown, setShown] = useState(memory);
  if (memory && memory !== shown) setShown(memory);
  return (
    <Dialog open={memory !== null} onOpenChange={(open) => !open && props.onClose()}>
      <DialogContent>{shown && <Connect memory={shown} {...props} />}</DialogContent>
    </Dialog>
  );
}

function Connect({ memory, books, links, onClose, onSave, onHide }: Props & { memory: Memory }) {
  const id = useId();
  const [other, setOther] = useState<Memory | null>(null);
  const [relation, setRelation] = useState<Relation | null>(null);
  const [name, setName] = useState("");
  const [saving, setSaving] = useState(false);
  const picked = useRef<HTMLDivElement>(null);
  useEffect(() => focusOn(other && picked.current), [other]);

  function pick(next: Memory) {
    // A pair that is linked already keeps its name until the reader changes it.
    const now = links.find((one) => one.other.id === next.id)?.link;
    setOther(next);
    setRelation(now?.relation ?? null);
    setName(now?.name ?? "");
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!other || !relation) return;
    setSaving(true);
    if (await onSave(other, relation, relation === "own" ? name.trim() : null)) onClose();
    else setSaving(false);
  }
  return (
    <form onSubmit={submit} className="contents">
      <DialogHeader>
        <DialogTitle>Link two pages</DialogTitle>
        <DialogDescription>
          Both pages stay as they are. Answers about a book do not use the link.
        </DialogDescription>
      </DialogHeader>
      <Quote memory={memory} books={books} />
      {other ? (
        <>
          <div ref={picked} className="outline-none">
            <p className="text-soft text-small">belongs together with</p>
            <Quote memory={other} books={books} />
            <button
              type="button"
              className="text-soft hover:text-voice text-small min-h-11 transition-colors"
              onClick={() => setOther(null)}
            >
              Choose another page
            </button>
          </div>
          <fieldset>
            <legend className="text-soft text-small">How do they belong together?</legend>
            <div className="mt-1.5 grid gap-2">
              {(Object.keys(RELATIONS) as Relation[]).map((one) => (
                <label
                  key={one}
                  className="border-rule has-checked:border-voice has-checked:bg-wash has-focus-visible:outline-ring flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border px-4 py-2 transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
                >
                  <input
                    type="radio"
                    name={`${id}-relation`}
                    className="accent-voice size-4 shrink-0"
                    checked={relation === one}
                    onChange={() => setRelation(one)}
                  />
                  <span className="min-w-0">
                    <span className="block">{RELATIONS[one].title}</span>
                    <span className="text-soft text-small block">{RELATIONS[one].what}</span>
                  </span>
                </label>
              ))}
            </div>
            {relation === "own" && (
              <div className="mt-3">
                <Label htmlFor={`${id}-name`}>Your words for it</Label>
                <Input
                  id={`${id}-name`}
                  value={name}
                  maxLength={LONGEST_NAME}
                  placeholder="Both are about coming home"
                  onChange={(event) => setName(event.target.value)}
                  className="mt-2"
                />
              </div>
            )}
          </fieldset>
        </>
      ) : (
        <Pages memory={memory} books={books} links={links} onPick={pick} onHide={onHide} />
      )}
      <DialogFooter>
        <Button type="button" variant="outline" disabled={saving} onClick={onClose}>
          Cancel
        </Button>
        {other && (
          <Button
            type="submit"
            disabled={saving || !relation || (relation === "own" && !name.trim())}
          >
            Link the pages
          </Button>
        )}
      </DialogFooter>
    </form>
  );
}

/** The pages that the reader can choose. Those that are close in meaning come first. */
function Pages({
  memory,
  books,
  links,
  onPick,
  onHide,
}: Pick<Props, "books" | "links" | "onHide"> & {
  memory: Memory;
  onPick: (other: Memory) => void;
}) {
  const [words, setWords] = useState("");
  const query = useDeferredValue(words.trim());
  const searching = query.length > 1;
  const hints = useSWR<Memory[]>(`/memories/${memory.id}/near`);
  const found = useMemories(searching ? { q: query, in_use: "true" } : { part: "pages" });
  const near = searching ? [] : (hints.data ?? []);
  const rest = found.memories?.filter(
    ({ id, kind }) =>
      id !== memory.id && kind !== "preference" && !near.some((hint) => hint.id === id),
  );
  const search = useRef<HTMLInputElement>(null);
  const row = (other: Memory) => (
    <button
      type="button"
      onClick={() => onPick(other)}
      className="border-rule hover:border-voice block w-full rounded-lg border px-4 py-3 text-left transition-colors"
    >
      <Quote
        memory={other}
        books={books}
        more={links.filter((one) => one.other.id === other.id).map(({ link }) => nameOf(link))}
      />
    </button>
  );
  return (
    <div className="space-y-5">
      <Input
        ref={search}
        type="search"
        value={words}
        maxLength={100}
        aria-label="Find the other page"
        placeholder="Find the other page"
        onChange={(event) => setWords(event.target.value)}
      />
      {near.length > 0 && (
        <section aria-label="Close in meaning">
          <h3 className="font-medium">Close in meaning</h3>
          <p className="text-soft text-small mt-1">
            Mitro found these in your other books. They are not linked until you do it.
          </p>
          <ul className="mt-3 space-y-3">
            {near.map((other) => (
              <li key={other.id}>
                {row(other)}
                <button
                  type="button"
                  aria-label={`Not this one: ${other.text}`}
                  className="text-soft hover:text-voice text-small min-h-11 px-4 transition-colors"
                  onClick={async () => {
                    if (!(await onHide(other))) return;
                    await hints.mutate();
                    search.current?.focus();
                  }}
                >
                  Not this one
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section aria-label="Your pages">
        {near.length > 0 && <h3 className="font-medium">Your other pages</h3>}
        {!rest && found.error && (
          <Problem message={messageOf(found.error)} onRetry={() => void found.refresh()} />
        )}
        <p role="status" className="text-soft text-small">
          {!rest && !found.error && "Opening your pages…"}
          {rest?.length === 0 &&
            (searching ? "No other page has these words." : near.length === 0 && NO_OTHER)}
        </p>
        <ul className="mt-3 space-y-3">
          {rest?.map((other) => (
            <li key={other.id}>{row(other)}</li>
          ))}
        </ul>
        <Older older={found.older} label="Show older pages" />
      </section>
    </div>
  );
}

const NO_OTHER = "Your journal has no other page yet.";

function Quote({
  memory,
  books,
  more = [],
}: {
  memory: Memory;
  books: Map<string, string>;
  more?: string[];
}) {
  const said = ownWords(memory);
  const about = [books.get(memory.book_id ?? "") ?? memory.book_title, ...more].filter(Boolean);
  return (
    <span className="block">
      <span lang={languageOf(said)} className="font-book line-clamp-4 text-lg break-words">
        {said}
      </span>
      {about.length > 0 && <span className="text-soft text-small block">{about.join(", ")}</span>}
    </span>
  );
}
