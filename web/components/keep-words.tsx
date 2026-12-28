"use client";

import Link from "next/link";
import { type FormEvent, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { messageOf, send } from "@/lib/api";
import { focusOn } from "@/lib/focus";
import { languageOf } from "@/lib/languages";
import type { Memory } from "@/lib/types";

const MOST = 600; // Characters of one memory.

type Props = {
  /** The reflection, or the highlight with the note. */
  source: { event_id: string } | { highlight_id: string };
  words: string;
  book: string;
  /** Where the words stand: the chapter, and the marked words of the book. */
  chapter: string | null;
  quote?: string;
};

/** The reader keeps their own words for answers about this book. Mitro does not write them again. */
export function KeepWords({ source, words, book, chapter, quote }: Props) {
  const plain = words.split(/\s+/).filter(Boolean).join(" ");
  const long = plain.length > MOST;
  const [open, setOpen] = useState(false);
  const [part, setPart] = useState(plain);
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [kept, setKept] = useState<string | null>(null);
  const done = useRef<HTMLParagraphElement>(null);

  async function save(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setProblem(null);
    try {
      const body = { ...source, ...(long && { text: part }) };
      setKept((await send<Memory>("POST", "/memories", { body })).id);
      setOpen(false);
    } catch (error) {
      setProblem(messageOf(error));
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      {kept ? (
        <p ref={done} tabIndex={-1} role="status" className="outline-none">
          Mitro keeps your words for this book.{" "}
          <Link href={`/memory#${kept}`} className="link">
            See them in the Journal
          </Link>
        </p>
      ) : (
        <Button type="button" variant="outline" onClick={() => setOpen(true)}>
          Keep for answers
        </Button>
      )}
      <Dialog open={open} onOpenChange={(next) => !saving && setOpen(next)}>
        <DialogContent
          finalFocus={() => {
            focusOn(done.current);
            return !done.current;
          }}
        >
          {/* The portal is a child of the form of a note. This form must not send that one. */}
          <form
            onSubmit={(event) => {
              event.stopPropagation();
              void save(event);
            }}
            className="contents"
          >
            <DialogHeader>
              <DialogTitle>Keep these words?</DialogTitle>
              <DialogDescription>
                Mitro can show them beside answers about this book, exactly as you wrote them. You
                can correct them, stop them or delete them in the Journal.
              </DialogDescription>
            </DialogHeader>
            {long ? (
              <div>
                <Label htmlFor="kept-part">Your note is long. Leave the part to keep</Label>
                <Textarea
                  id="kept-part"
                  value={part}
                  rows={6}
                  className="mt-2"
                  onChange={(event) => setPart(event.target.value)}
                />
                <p className="text-soft text-small mt-1 tabular-nums">
                  {part.trim().length} of at most {MOST} characters
                </p>
              </div>
            ) : (
              <blockquote
                lang={languageOf(plain)}
                className="font-book max-h-60 overflow-y-auto text-lg break-words"
              >
                {plain}
              </blockquote>
            )}
            <div className="text-soft text-small">
              <p>{[book, chapter].filter(Boolean).join(", ")}</p>
              {quote && (
                <p lang="en" className="font-book mt-1 line-clamp-2">
                  {quote}
                </p>
              )}
            </div>
            {problem && (
              <p role="alert" className="text-brick">
                {problem}
              </p>
            )}
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                disabled={saving}
                onClick={() => setOpen(false)}
              >
                Not now
              </Button>
              <Button
                type="submit"
                disabled={saving || part.trim().length < 3 || part.trim().length > MOST}
              >
                Keep them
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}
