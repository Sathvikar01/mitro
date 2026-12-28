"use client";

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
import { send } from "@/lib/api";
import { focusOn } from "@/lib/focus";
import { languageOf } from "@/lib/languages";
import { ownWords } from "@/lib/memory";
import { RetryKey } from "@/lib/retry-key";
import type { Memory } from "@/lib/types";

/** The id of the version that takes its place. */
export const correctMemory = async (id: string, text: string, key: string) =>
  (
    await send<{ id: string }>("POST", `/memories/${id}/correction`, {
      body: { text, idempotency_key: key },
    })
  ).id;

/** The reader changes what Mitro remembers. The words that it comes from stay as they are. */
export function CorrectMemory({
  memory,
  onClose,
  onSave,
}: {
  memory: Memory | null;
  onClose: () => void;
  /** The id of the new version, or null when it was not saved. */
  onSave: (text: string, key: string) => Promise<string | null>;
}) {
  const [text, setText] = useState(memory?.text ?? "");
  const [saving, setSaving] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const keys = useRef(new RetryKey());
  const made = useRef<string | null>(null);
  const editor = useRef<HTMLTextAreaElement>(null);
  const said = memory && ownWords(memory);
  const changed = text.trim() !== (memory?.text ?? "");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    made.current = await onSave(text.trim(), keys.current.for(text.trim()));
    if (made.current) onClose();
    else setSaving(false);
  }
  const leave = () => (changed ? setLeaving(true) : onClose());

  return (
    <Dialog open={memory !== null} onOpenChange={(open) => !open && !saving && leave()}>
      <DialogContent
        // The button that opened this goes away with the old version. The new one takes the focus.
        finalFocus={() => {
          const version = document.getElementById(made.current ?? "");
          focusOn(version);
          return !version;
        }}
      >
        <form onSubmit={submit} className="contents">
          <DialogHeader>
            <DialogTitle>Correct this memory</DialogTitle>
            <DialogDescription>
              Your version takes the place of this one. The older version stays in your journal,
              under “Set aside”.
            </DialogDescription>
          </DialogHeader>
          {said !== memory?.text && (
            <div>
              <p className="text-soft text-small">Your own words. They do not change.</p>
              <p lang={languageOf(said!)} className="mt-1 max-h-40 overflow-y-auto break-words">
                {said}
              </p>
            </div>
          )}
          <div>
            <Label htmlFor="your-version">What Mitro remembers</Label>
            <Textarea
              id="your-version"
              ref={editor}
              value={text}
              rows={4}
              maxLength={400}
              autoFocus
              lang={languageOf(text)}
              placeholder="In any language, in your own words"
              onChange={(event) => {
                setText(event.target.value);
                setLeaving(false);
              }}
              className="mt-2"
            />
          </div>
          {leaving ? (
            <div role="alert">
              <p>Your changes are not saved.</p>
              <DialogFooter className="mt-3">
                <Button type="button" variant="outline" onClick={onClose}>
                  Discard changes
                </Button>
                <Button
                  type="button"
                  onClick={() => {
                    setLeaving(false);
                    editor.current?.focus();
                  }}
                >
                  Keep editing
                </Button>
              </DialogFooter>
            </div>
          ) : (
            <DialogFooter>
              <Button type="button" variant="outline" disabled={saving} onClick={leave}>
                Cancel
              </Button>
              <Button type="submit" disabled={saving || !changed || text.trim().length < 3}>
                Save my version
              </Button>
            </DialogFooter>
          )}
        </form>
      </DialogContent>
    </Dialog>
  );
}
