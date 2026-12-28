import type { Limit } from "./memory";
import type { Version } from "./types";

const day = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "long", year: "numeric" });

export const versionsPath = (id: string, limit?: Limit | null) =>
  `/memories/${id}/versions${limit ? `?${new URLSearchParams(limit)}` : ""}`;

/** What made this version. A correction of Mitro is not another opinion of the reader. */
export function changeOf({ change, status }: Version): string {
  const made = {
    first: "First",
    changed: "Then you said something newer",
    corrected: "You corrected Mitro",
    kept: "You kept your own words",
    wider: "You let it count in every book",
  }[change];
  return status === "retracted" ? `${made}, and later took it back` : made;
}

/**
 * `said` is the day and the place of the words. `read` tells when Mitro read them or when they were
 * taken back, if that was another day.
 */
export function daysOf({ change, words, processed_at, closed_at }: Version) {
  const last = words.at(-1);
  const date = (at: string) => day.format(new Date(at));
  const said = date(last?.created_at ?? processed_at);
  const read = date(processed_at);
  const own = change !== "first" && change !== "changed"; // No run was needed.
  return {
    // The place of a correction is only the one of the older words.
    said: [said, change !== "corrected" && last?.chapter_title].filter(Boolean).join(", "),
    read:
      [
        !own && read !== said && `Mitro read this on ${read}.`,
        closed_at && `You took it back on ${date(closed_at)}.`,
      ]
        .filter(Boolean)
        .join(" ") || null,
  };
}
