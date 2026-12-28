"use client";

import { useState } from "react";

import { CheckIcon } from "@/components/icons";
import { lastDays, weekText } from "@/lib/today";
import type { Today } from "@/lib/types";

/** The last seven days as they were. There is no streak to keep. */
export function Week({ week }: { week: Today["week"] }) {
  const [now] = useState(() => new Date());
  const names = lastDays(week.days.length, now);
  return (
    <section aria-labelledby="week">
      <h2 id="week" className="display text-[1.55rem] leading-tight">
        Reading activity
      </h2>
      <p className="sr-only">{weekText(week)}</p>
      <ol className="mt-5 flex max-w-88 justify-between gap-1">
        {week.days.map((read, index) => (
          <li key={index} className="text-soft text-center text-xs">
            <span aria-hidden>{names[index].slice(0, 3)}</span>
            <span
              aria-hidden
              className={`mx-auto mt-2 grid size-7 place-items-center rounded-full ${read ? "bg-teal text-on-teal" : "bg-paper border-rule border"}`}
            >
              {read ? (
                <CheckIcon className="size-4" strokeWidth={2.4} />
              ) : (
                <span className="bg-field size-1 rounded-full" />
              )}
            </span>
            <span className="sr-only">
              {names[index]}: {read ? "you read" : "no reading"}
            </span>
          </li>
        ))}
      </ol>
      <p aria-hidden className="text-soft mt-4 text-sm">
        <strong className="text-ink font-semibold">
          {week.days.filter(Boolean).length} of {week.days.length} days
        </strong>{" "}
        {week.minutes > 0 && (
          <>
            and <strong className="text-ink font-semibold">{week.minutes} minutes</strong>
          </>
        )}
      </p>
    </section>
  );
}
