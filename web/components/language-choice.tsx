"use client";

import { useId } from "react";
import { toast } from "sonner";
import useSWR from "swr";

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
  const group = useId(); // Two of them can be on one page.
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
    <fieldset className={className}>
      <legend className={legendClassName || "mb-2 font-medium"}>{legend}</legend>
      <div className="border-field inline-flex max-w-full rounded-lg border p-1">
        {LANGUAGES.map((l) => (
          <label
            key={l.id}
            className="has-checked:bg-aqua has-checked:ring-voice hover:not-has-checked:bg-wash has-focus-visible:outline-ring relative flex h-10 cursor-pointer items-center rounded-md px-4 font-medium transition-colors duration-300 has-checked:text-[#14302f] has-checked:ring-2 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 max-[22rem]:px-3"
          >
            <input
              type="radio"
              name={group}
              className="absolute inset-0 cursor-pointer opacity-0"
              checked={me?.answer_language === l.id}
              disabled={!me}
              onChange={() => choose(l.id)}
            />
            <span lang={l.id}>{l.own}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
