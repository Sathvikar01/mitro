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
import { briefingWords } from "@/lib/briefing-words";
import { languageOf } from "@/lib/languages";
import { ownWords } from "@/lib/memory";
import { RetryKey } from "@/lib/retry-key";
import type { Language, Memory } from "@/lib/types";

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
  language = "en",
  onClose,
  onSave,
}: {
  memory: Memory | null;
  /** The language of the page that opens this. */
  language?: Language;
  onClose: () => void;
  /** The id of the new version, or null when it was not saved. */
  onSave: (text: string, key: string) => Promise<string | null>;
}) {
  const words = briefingWords(language);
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
        lang={language}
        // The button that opened this goes away with the old version. The new one takes the focus.
        finalFocus={() => {
          const version = document.getElementById(made.current ?? "");
          focusOn(version);
          return !version;
        }}
      >
        <form onSubmit={submit} className="contents">
          <DialogHeader>
            <DialogTitle>{words.fix}</DialogTitle>
            <DialogDescription>
              {words.about} <span lang="en">“Set aside”</span>
              {words.end}
            </DialogDescription>
          </DialogHeader>
          {said !== memory?.text && (
            <div>
              <p className="text-soft text-small">{words.said}</p>
              <p lang={languageOf(said!)} className="mt-1 max-h-40 overflow-y-auto break-words">
                {said}
              </p>
            </div>
          )}
          <div>
            <Label htmlFor="your-version">{words.remembers}</Label>
            <Textarea
              id="your-version"
              ref={editor}
              value={text}
              rows={4}
              maxLength={400}
              autoFocus
              lang={text ? languageOf(text) : language}
              placeholder={words.hint}
              onChange={(event) => {
                setText(event.target.value);
                setLeaving(false);
              }}
              className="mt-2"
            />
          </div>
          {leaving ? (
            <div role="alert">
              <p>{words.unsaved}</p>
              <DialogFooter className="mt-3">
                <Button type="button" variant="outline" onClick={onClose}>
                  {words.discard}
                </Button>
                <Button
                  type="button"
                  onClick={() => {
                    setLeaving(false);
                    editor.current?.focus();
                  }}
                >
                  {words.keep}
                </Button>
              </DialogFooter>
            </div>
          ) : (
            <DialogFooter>
              <Button type="button" variant="outline" disabled={saving} onClick={leave}>
                {words.cancel}
              </Button>
              <Button type="submit" disabled={saving || !changed || text.trim().length < 3}>
                {words.save}
              </Button>
            </DialogFooter>
          )}
        </form>
      </DialogContent>
    </Dialog>
  );
}
