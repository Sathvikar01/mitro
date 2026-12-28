"use client";

import { useId, useRef, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";

import { Button } from "@/components/ui/button";
import { FIELD } from "@/components/ui/input";
import { messageOf, send } from "@/lib/api";
import { choices } from "@/lib/choices";
import { LANGUAGES } from "@/lib/languages";
import type { Language, Profile } from "@/lib/types";

const nameOf = (id: Language) => LANGUAGES.find((l) => l.id === id)!.name;
const save = choices<Language>(); // For every selector on the page: they show one setting.

/** The language of the answers. It is one setting for the whole app. */
export function LanguageChoice({
  legend,
  legendClassName = "",
  className = "",
  sessionId = null,
}: {
  legend: string;
  legendClassName?: string;
  className?: string;
  sessionId?: string | null;
}) {
  const field = useId(); // Two of them can be on one page.
  const { data: me, mutate } = useSWR<Profile>("/me");

  const [state, setState] = useState<"saving" | "saved" | { failed: Language; why: string } | null>(
    null,
  );
  const select = useRef<HTMLSelectElement>(null);

  async function choose(next: Language) {
    if (!me || next === me.answer_language) return;
    const show = (language: Language) =>
      mutate((now) => now && { ...now, answer_language: language }, { revalidate: false });
    setState("saving");
    const ending = save(me.answer_language, next, (value) =>
      send("POST", "/statements", {
        body: {
          statement: {
            event_type: "PREFERENCE_STATED",
            preference: "answer_language",
            value,
          },
          session_id: sessionId,
          idempotency_key: crypto.randomUUID(),
        },
      }),
    );
    await show(next);
    const { saved, last, error } = await ending;
    if (!last) return; // The reader chose again. Only that choice counts.
    if (!error) return setState("saved");
    await show(saved);
    if (select.current) setState({ failed: next, why: messageOf(error) });
    else toast.error(`${nameOf(next)} is not saved. ${messageOf(error)}`); // The panel is closed.
  }

  const failed = state !== null && typeof state === "object" ? state : null;
  return (
    <div className={className}>
      <label htmlFor={field} className={`block ${legendClassName || "mb-2 font-medium"}`}>
        {legend}
      </label>
      <select
        ref={select}
        id={field}
        className={`${FIELD} h-12 max-w-xs px-3.5`}
        value={me?.answer_language ?? "en"}
        disabled={!me}
        onChange={(event) => choose(event.target.value as Language)}
      >
        {LANGUAGES.map((l) => (
          <option key={l.id} value={l.id} lang={l.id}>
            {l.id === "en" ? l.name : `${l.own} (${l.name})`}
          </option>
        ))}
      </select>
      <p role="status" className={`text-soft text-small ${state ? "mt-2" : ""}`}>
        {state === "saving" && "Saving…"}
        {state === "saved" && "Saved"}
        {failed && `${nameOf(failed.failed)} is not saved. ${failed.why}`}
      </p>
      {failed && (
        <Button
          variant="outline"
          className="mt-3"
          onClick={() => {
            select.current?.focus(); // This button goes away.
            void choose(failed.failed);
          }}
        >
          Try {nameOf(failed.failed)} again
        </Button>
      )}
    </div>
  );
}
