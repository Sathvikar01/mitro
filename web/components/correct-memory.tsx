"use client";

import { type FormEvent, useState } from "react";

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
import { Textarea } from "@/components/ui/textarea";
import { send } from "@/lib/api";

export const correctMemory = (id: string, text: string, key: string) =>
  send("POST", `/memories/${id}/correction`, { body: { text, idempotency_key: key } });

/** The reader replaces what Mitro remembers with their own words. */
export function CorrectMemory({
  remembered,
  onClose,
  onSave,
}: {
  remembered: string | null;
  onClose: () => void;
  onSave: (text: string, key: string) => Promise<boolean>;
}) {
  const [text, setText] = useState("");
  const [saving, setSaving] = useState(false);
  const [key] = useState(() => crypto.randomUUID()); // One key for each opened correction.
  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    if (await onSave(text.trim(), key)) onClose();
    else setSaving(false);
  }
  return (
    <Dialog open={remembered !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={submit} className="contents">
          <DialogHeader>
            <DialogTitle>Correct this memory</DialogTitle>
            <DialogDescription>
              Mitro remembers: “{remembered}” Your version replaces it.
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
