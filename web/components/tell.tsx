"use client";

import { type FormEvent, type ReactNode, useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { Scope } from "@/lib/types";

const WHERE: Record<Scope, { title: string; what: string }> = {
  session: { title: "Only now", what: "Until you close this book" },
  book: { title: "One book", what: "Each time you read it" },
  all: { title: "Every book", what: "Until you change it" },
};

/** The reader tells Mitro how the answers should be, and chooses where that counts. */
export function Tell({
  scopes,
  thisBook = false,
  children,
  ready = true,
  onTell,
}: {
  scopes: Scope[];
  /** The book is open, so nobody has to choose it. */
  thisBook?: boolean;
  /** The choice of the book, under "One book". */
  children?: ReactNode;
  /** False while a book is still to be chosen. */
  ready?: boolean;
  onTell: (words: string, scope: Scope) => Promise<boolean>;
}) {
  const id = useId();
  const [text, setText] = useState("");
  // No choice is made for the reader: a wish for every book lasts long.
  const [scope, setScope] = useState<Scope | null>(null);
  const [saving, setSaving] = useState(false);
  const missing = !scope || (scope === "book" && !ready);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!scope) return;
    setSaving(true);
    if (await onTell(text.trim(), scope)) {
      setText("");
      setScope(null);
    }
    setSaving(false);
  }
  return (
    <form onSubmit={submit} className="mt-6">
      <Label htmlFor={id}>Tell Mitro in your own words</Label>
      <Textarea
        id={id}
        value={text}
        rows={3}
        maxLength={300}
        placeholder="Short answers, with examples from daily life"
        onChange={(event) => setText(event.target.value)}
        className="mt-2"
      />
      <fieldset className="mt-3">
        <legend className="text-soft text-small">Where does this count?</legend>
        <div className="mt-1.5 grid gap-2">
          {scopes.map((one) => (
            <label
              key={one}
              className="border-rule has-checked:border-voice has-checked:bg-wash has-focus-visible:outline-ring flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border px-4 py-2 transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
            >
              <input
                type="radio"
                name={`${id}-where`}
                className="accent-voice size-4 shrink-0"
                checked={scope === one}
                onChange={() => setScope(one)}
              />
              <span className="min-w-0">
                <span className="block">
                  {one === "book" && thisBook ? "This book" : WHERE[one].title}
                </span>
                <span className="text-soft text-small block">{WHERE[one].what}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      {scope === "book" && children}
      <Button
        type="submit"
        variant="outline"
        className="mt-3"
        disabled={saving || missing || text.trim().length < 3}
      >
        Remember this
      </Button>
      {missing && text.trim().length >= 3 && (
        <p className="text-soft text-small mt-2">
          {scope ? "Choose the book first." : "Choose first where this counts."}
        </p>
      )}
    </form>
  );
}
