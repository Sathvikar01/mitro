"use client";

import { useState } from "react";

import { lastDays, minutesText } from "@/lib/today";
import type { Today } from "@/lib/types";
import { fill, useWords } from "@/lib/words";
import { TODAY } from "@/lib/words/pages";

/** The last seven days as they were. The streak stands above it, in `habits.tsx`. */
export function Week({ week }: { week: Today["week"] }) {
  const [now] = useState(() => new Date());
  const { t, lang } = useWords(TODAY);
  const names = lastDays(week.days.length, now, lang);
  const letters = lastDays(week.days.length, now, lang, "narrow");
  const read = week.days.filter(Boolean).length;
  return (
    <section
      lang={lang}
      aria-labelledby="week"
      className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2"
    >
      <div>
        <h2 id="week" className="font-medium">
          {t.activity}
        </h2>
        <p className="text-soft text-sm">
          {fill(t.days, { count: read, all: week.days.length })}
          {week.minutes > 0 && `, ${minutesText(week.minutes, lang)}`}
        </p>
      </div>
      <ol className="flex gap-0.5 sm:gap-1">
        {week.days.map((read, index) => (
          <li
            key={index}
            className={`grid size-6 place-items-center rounded-full text-xs sm:size-7 ${read ? "bg-teal text-on-teal font-medium" : "border-rule text-soft border"}`}
          >
            <span aria-hidden>{letters[index]}</span>
            <span className="sr-only">
              {names[index]}: {read ? t.didRead : t.noRead}
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}
