"use client";

import { useState } from "react";

import { ConfirmDelete } from "@/components/confirm-delete";
import { CloseIcon, TrashIcon } from "@/components/icons";
import { KeepWords } from "@/components/keep-words";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { languageOf } from "@/lib/languages";
import type { Highlight } from "@/lib/types";

export function NoteEditor({
  highlight,
  sharing,
  keepFor,
  onPick,
  onSave,
  onDelete,
  onClose,
}: {
  highlight: Highlight;
  /** The highlights that share words with this one, and this one. On the page, one hides another. */
  sharing: Highlight[];
  /** Where the note stands. Null while the reader reads without memory. */
  keepFor: { book: string; chapter: string } | null;
  onPick: (id: string) => void;
  /** Tells if the note is saved. */
  onSave: (note: string) => Promise<boolean>;
  onDelete: () => void;
  onClose: () => void;
}) {
  const [note, setNote] = useState(highlight.note ?? "");
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);

  /** Opens another note. New words in this one are saved first, so that they are not lost. */
  async function pick(id: string) {
    const words = note.trim();
    setBusy(true);
    if (!words || words === (highlight.note ?? "") || (await onSave(words))) onPick(id);
    setBusy(false);
  }

  return (
    <>
      <form
        aria-label="Your note"
        className="bg-leaf min-[70rem]:rise p-6 min-[70rem]:rounded-xl min-[70rem]:shadow-(--lift)"
        onSubmit={async (event) => {
          event.preventDefault();
          setBusy(true);
          await onSave(note.trim());
          setBusy(false);
        }}
      >
        {sharing.length > 1 && (
          <nav aria-label="Highlights that share these words" className="mb-5">
            <p className="text-soft text-small">{sharing.length} highlights share these words</p>
            <ul className="mt-2 space-y-1">
              {sharing.map((one) => (
                <li key={one.id}>
                  <button
                    type="button"
                    disabled={busy}
                    aria-current={one.id === highlight.id ? "true" : undefined}
                    onClick={() => one.id !== highlight.id && void pick(one.id)}
                    className="hover:bg-wash aria-[current=true]:bg-wash min-h-11 w-full rounded-md px-3 py-2 text-left transition-colors"
                  >
                    <span
                      lang={one.note ? languageOf(one.note) : undefined}
                      className={`line-clamp-2 ${one.note ? "" : "text-soft"}`}
                    >
                      {one.note || "No note yet"}
                    </span>
                    <span lang="en" className="font-book text-soft text-small line-clamp-1">
                      {one.quote}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </nav>
        )}
        <div className="flex items-start gap-3">
          <blockquote lang="en" className="font-book line-clamp-3 flex-1 text-lg">
            <span className="mark">{highlight.quote}</span>
          </blockquote>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Close"
            className="-mt-2 -mr-3"
            onClick={onClose}
          >
            <CloseIcon />
          </Button>
        </div>
        <Textarea
          value={note}
          autoFocus
          rows={4}
          maxLength={4000}
          aria-label="Your note"
          placeholder="Write a note"
          onChange={(event) => setNote(event.target.value)}
          className="mt-4"
        />
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
          <Button
            type="button"
            variant="ghost"
            className="-ml-3 px-3"
            onClick={() => (highlight.note || note.trim() ? setAsking(true) : onDelete())}
          >
            <TrashIcon />
            Delete highlight
          </Button>
          <Button type="submit" disabled={busy}>
            Save note
          </Button>
        </div>
      </form>
      {keepFor && highlight.note && note.trim() === highlight.note && (
        <div className="bg-leaf px-6 pb-6 min-[70rem]:mt-2 min-[70rem]:rounded-xl min-[70rem]:pt-6 min-[70rem]:shadow-(--lift)">
          <KeepWords
            source={{ highlight_id: highlight.id }}
            words={highlight.note}
            quote={highlight.quote}
            {...keepFor}
          />
        </div>
      )}
      <ConfirmDelete
        open={asking}
        title="Delete the highlight and its note?"
        keep="Keep it"
        action="Delete"
        onClose={() => setAsking(false)}
        onDelete={() => {
          setAsking(false);
          onDelete();
        }}
      >
        The words of the book stay. You cannot undo it.
      </ConfirmDelete>
    </>
  );
}
