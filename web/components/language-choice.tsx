"use client";

import { useId, useRef, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";

import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { messageOf, send } from "@/lib/api";
import { choices } from "@/lib/choices";
import { LANGUAGES } from "@/lib/languages";
import type { Language, Profile } from "@/lib/types";

const nameOf = (id: Language) => LANGUAGES.find((l) => l.id === id)!.name;
const save = choices<Language>(); // For every selector on the page: they show one setting.

/** The words for a language that the server did not take. */
export const notSaved = (language: Language, why: string) =>
  `${nameOf(language)} is not saved. ${why}`;

/** The language of the answers, and the way to change it. It is one setting for the whole app. */
export function useAnswerLanguage(sessionId: string | null = null) {
  const { data: me, mutate } = useSWR<Profile>("/me");

  /** Shows the choice at once and saves it. Null: the reader chose again, and only that counts. */
  async function choose(next: Language): Promise<{ why: string | null } | null> {
    const show = (language: Language) =>
      mutate((now) => now && { ...now, answer_language: language }, { revalidate: false });
    const ending = save(me?.answer_language ?? "en", next, (value) =>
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
    if (me) await show(next);
    const { saved, last, error } = await ending;
    if (!me) void mutate(); // The first answer about the reader can be older than this choice.
    if (!last) return null;
    if (!error) return { why: null };
    if (me) await show(saved);
    return { why: messageOf(error) };
  }

  return { me, choose };
}

/** One field for the language of the answers. */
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
  const { me, choose: change } = useAnswerLanguage(sessionId);

  const [state, setState] = useState<"saving" | "saved" | { failed: Language; why: string } | null>(
    null,
  );
  const select = useRef<HTMLSelectElement>(null);

  async function choose(next: Language) {
    if (!me || next === me.answer_language) return;
    setState("saving");
    const ended = await change(next);
    if (!ended) return;
    if (!ended.why) return setState("saved");
    if (select.current) setState({ failed: next, why: ended.why });
    else toast.error(notSaved(next, ended.why)); // The panel is closed.
  }

  const failed = state !== null && typeof state === "object" ? state : null;
  return (
    <div className={className}>
      <label htmlFor={field} className={`block ${legendClassName || "mb-2 font-medium"}`}>
        {legend}
      </label>
      <Select
        ref={select}
        id={field}
        value={me?.answer_language ?? "en"}
        disabled={!me}
        onChange={(event) => choose(event.target.value as Language)}
      >
        {LANGUAGES.map((l) => (
          <option key={l.id} value={l.id} lang={l.id}>
            {l.id === "en" ? l.name : `${l.own} (${l.name})`}
          </option>
        ))}
      </Select>
      <p role="status" className={`text-soft text-small ${state ? "mt-2" : ""}`}>
        {state === "saving" && "Saving…"}
        {state === "saved" && "Saved"}
        {failed && notSaved(failed.failed, failed.why)}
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
