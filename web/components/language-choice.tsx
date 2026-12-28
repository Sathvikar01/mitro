"use client";

import { useId } from "react";
import { toast } from "sonner";
import useSWR from "swr";

import { FIELD } from "@/components/ui/input";
import { messageOf, send } from "@/lib/api";
import { LANGUAGES } from "@/lib/languages";
import type { Language, Profile } from "@/lib/types";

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

  async function choose(next: Language) {
    if (!me || next === me.answer_language) return;
    await mutate({ ...me, answer_language: next }, { revalidate: false });
    try {
      await send("POST", "/statements", {
        body: {
          statement: {
            event_type: "PREFERENCE_STATED",
            preference: "answer_language",
            value: next,
          },
          session_id: sessionId,
          idempotency_key: crypto.randomUUID(),
        },
      });
    } catch (error) {
      toast.error(`The language is not saved. ${messageOf(error)}`);
      // Show what the server has, unless the reader chose again in the meantime.
      await mutate(
        (now) =>
          now?.answer_language === next ? { ...now, answer_language: me.answer_language } : now,
        { revalidate: false },
      );
    }
  }

  return (
    <div className={className}>
      <label htmlFor={field} className={`block ${legendClassName || "mb-2 font-medium"}`}>
        {legend}
      </label>
      <select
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
    </div>
  );
}
