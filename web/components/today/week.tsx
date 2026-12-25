"use client";

import { useState } from "react";

import { lastDays, weekText } from "@/lib/today";
import type { Today } from "@/lib/types";

/** The last seven days as they were. There is no streak to keep. */
export function Week({ week }: { week: Today["week"] }) {
  const [now] = useState(() => new Date());
  const names = lastDays(week.days.length, now);
  return (
    <section aria-labelledby="week" className="mt-10 flex flex-wrap items-center gap-x-6 gap-y-3">
      <h2 id="week" className="sr-only">
        Your last 7 days
      </h2>
      <ol className="flex gap-2.5">
        {week.days.map((read, index) => (
          <li key={index} className="text-ink-soft w-6 text-center text-sm">
            <span
              aria-hidden
              className={`mx-auto mb-1 block size-4 rounded-full border-2 ${read ? "bg-haldi border-haldi" : "border-rule"}`}
            />
            <span aria-hidden>{names[index][0]}</span>
            <span className="sr-only">
              {names[index]}: {read ? "you read" : "no reading"}
            </span>
          </li>
        ))}
      </ol>
      <p className="text-ink-soft">{weekText(week)}</p>
    </section>
  );
}
