"use client";

import { Trash2, X } from "lucide-react";
import { useState } from "react";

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
  return (
    <form
      aria-label="Your note"
      className="bg-page rounded-lg p-5"
      onSubmit={async (event) => {
        event.preventDefault();
        setBusy(true);
        await onSave(note.trim());
        setBusy(false);
      }}
    >
      <div className="flex items-start gap-3">
        <blockquote className="font-book line-clamp-3 flex-1 text-[1.0625rem]">
          <span className="mark cursor-auto">{highlight.quote}</span>
        </blockquote>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          aria-label="Close"
          className="-mt-1 -mr-2"
          onClick={onClose}
        >
          <X />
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
        className="mt-4 min-h-24 text-base md:text-base"
      />
      <div className="mt-3 flex items-center justify-between">
        <Button
          type="button"
          variant="ghost"
          size="lg"
          className="text-ink-soft"
          onClick={onDelete}
        >
          <Trash2 />
          Delete highlight
        </Button>
        <Button type="submit" size="lg" disabled={busy}>
          Save note
        </Button>
      </div>
    </form>
  );
}
