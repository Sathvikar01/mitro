"use client";

import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import type { KeyedMutator } from "swr";

import { Problem } from "@/components/loading";
import { SaidView } from "@/components/said";
import { Button } from "@/components/ui/button";
import { messageOf, send } from "@/lib/api";
import { SPREAD } from "@/lib/column";
import { focusOn } from "@/lib/focus";
import { asSeen, TITLES, unseenIds, without } from "@/lib/insights";
import { languageOf } from "@/lib/languages";
import type { Insight } from "@/lib/types";

const FIRST = 2; // The pages of the journal must stay near.

/** What Mitro noticed between the thoughts of the reader, and the way to say no. */
export function Noticed({
  insights = [],
  error,
  books,
  onChange,
}: {
  insights?: Insight[];
  error: unknown;
  books: Map<string, string>;
  onChange: KeyedMutator<Insight[]>;
}) {
  const [all, setAll] = useState(false);
  const title = useRef<HTMLHeadingElement>(null);
  const shown = all ? insights : insights.slice(0, FIRST);

  // Today then stops to tell about these. When this fails, the next visit does it.
  const fresh = unseenIds(shown).join(" ");
  useEffect(() => {
    if (!fresh) return;
    const ids = fresh.split(" ");
    send("POST", "/insights/seen", { body: { ids } })
      .then(() => onChange((now) => now && asSeen(now, ids), { revalidate: false }))
      .catch(() => undefined);
  }, [fresh, onChange]);

  async function dismiss({ id }: Insight) {
    focusOn(title.current);
    const left = (now: Insight[] | undefined) => without(now ?? [], id);
    try {
      await onChange(
        async (now) => {
          await send("POST", `/insights/${id}/dismissal`);
          return left(now);
        },
        { optimisticData: left, rollbackOnError: true, revalidate: false },
      );
      toast("Removed. Mitro will not put these together again.");
    } catch (problem) {
      toast.error(messageOf(problem));
    }
  }

  return (
    <section aria-labelledby="noticed" className="mt-2">
      <h2 id="noticed" ref={title} className="display text-title">
        What Mitro noticed
      </h2>
      {error && !insights.length ? (
        <Problem message={messageOf(error)} onRetry={() => void onChange()} />
      ) : (
        !insights.length && (
          <p className="text-soft mt-2 max-w-[56ch] text-pretty">
            Nothing yet. When two of your thoughts belong together, you see them here.
          </p>
        )
      )}
      <ul className="divide-rule divide-y *:py-8 *:first:pt-6 *:last:pb-0">
        {shown.map((insight) => (
          <li key={insight.id} className={`${SPREAD} gap-y-5 lg:items-start`}>
            <div className="min-w-0">
              <h3 className="font-medium">{TITLES[insight.kind]}</h3>
              <ol className="border-sand mt-4 space-y-6 border-l-2 pl-5">
                {insight.pages.map((said, index) => (
                  <li key={said.memory_id}>
                    <SaidView
                      said={said}
                      books={books}
                      label={insight.kind === "change" ? (index ? "Now" : "Before") : undefined}
                      large
                    />
                  </li>
                ))}
              </ol>
            </div>
            <div className="min-w-0">
              <h4 className="font-medium">Why Mitro put these together</h4>
              <p lang={languageOf(insight.reason)} className="mt-1 text-pretty">
                {insight.reason}
              </p>
              <Button
                variant="outline"
                className="mt-4"
                aria-label={`Not right: ${insight.reason}`}
                onClick={() => void dismiss(insight)}
              >
                Not right
              </Button>
            </div>
          </li>
        ))}
      </ul>
      {!all && insights.length > FIRST && (
        <Button variant="outline" className="mt-8" onClick={() => setAll(true)}>
          Show all {insights.length}
        </Button>
      )}
    </section>
  );
}
