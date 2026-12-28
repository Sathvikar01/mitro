import useSWR from "swr";

import { messageOf } from "@/lib/api";
import { languageOf } from "@/lib/languages";
import { changeOf, daysOf, versionsPath } from "@/lib/versions";
import type { Limit } from "@/lib/memory";
import type { Memory, Version } from "@/lib/types";

/**
 * How a thought of the reader changed, oldest first. The date is the one of the words. When Mitro
 * read them on another day, or the reader corrected Mitro, that stands apart.
 */
export function Changes({ memory, limit }: { memory: Memory; limit?: Limit | null }) {
  const { data, error } = useSWR<Version[]>(versionsPath(memory.id, limit));
  if (error) return <p className="text-soft text-small">{messageOf(error)}</p>;
  if (!data) return <p className="text-soft text-small">Opening the older versions…</p>;
  if (data.length < 2)
    return <p className="text-soft text-small">There is no other version to show.</p>;
  return (
    <section aria-label="How this changed">
      <ol className="border-rule space-y-5 border-l pl-5">
        {data.map((version) => {
          const { said, read } = daysOf(version);
          return (
            <li key={version.id} aria-current={version.id === memory.id ? "true" : undefined}>
              <p className="text-small font-medium">{changeOf(version)}</p>
              {version.words.map(
                (event) =>
                  event.words && (
                    <p key={event.event_id} lang={languageOf(event.words)} className="break-words">
                      {event.words}
                    </p>
                  ),
              )}
              <p className="text-soft text-small mt-1">{said}</p>
              {read && <p className="text-soft text-small">{read}</p>}
              {version.understood && (
                <p className="text-soft text-small mt-1">
                  Mitro understood: <span lang="en">{version.understood}</span>
                </p>
              )}
              {version.mistaken && (
                <p className="text-soft text-small mt-1">
                  Mitro understood these words wrongly. You corrected it.
                </p>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
