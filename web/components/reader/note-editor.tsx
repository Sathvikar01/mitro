"use client";

import { useState } from "react";

import { ConfirmDelete } from "@/components/confirm-delete";
import { CloseIcon, TrashIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import type { Highlight } from "@/lib/types";

export function NoteEditor({
  highlight,
  onSave,
  onDelete,
  onClose,
}: {
  highlight: Highlight;
  onSave: (note: string) => Promise<void>;
  onDelete: () => void;
  onClose: () => void;
}) {
  const [note, setNote] = useState(highlight.note ?? "");
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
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
