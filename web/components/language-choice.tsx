"use client";

import useSWR from "swr";

import { send } from "@/lib/api";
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
  const { data: me, mutate } = useSWR<Profile>("/me");

  async function choose(next: Language) {
    if (!me || next === me.answer_language) return;
    await mutate({ ...me, answer_language: next }, { revalidate: false });
    await send("POST", "/statements", {
      body: {
        statement: { event_type: "PREFERENCE_STATED", preference: "answer_language", value: next },
        session_id: sessionId,
        idempotency_key: crypto.randomUUID(),
      },
    }).catch(() => undefined); // The choice still applies here. The next one is saved again.
  }

  return (
    <fieldset className={`flex flex-wrap items-center gap-x-4 gap-y-1 ${className}`}>
      <legend className={legendClassName}>{legend}</legend>
      {LANGUAGES.map((l) => (
        <label key={l.id} className="flex cursor-pointer items-center gap-1.5 py-1">
          <input
            type="radio"
            name="answer-language"
            className="accent-peacock size-4"
            checked={me?.answer_language === l.id}
            disabled={!me}
            onChange={() => choose(l.id)}
          />
          <span lang={l.id}>{l.own}</span>
        </label>
      ))}
    </fieldset>
  );
}
