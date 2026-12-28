import type { Plan, Today } from "./types";

export const placeIn = (bookId: string, seq?: number) =>
  `/read/${bookId}${seq ? `?at=${seq}` : ""}`;

/** `book` is a book that the reader chose. Without it, the server takes the one read last. */
export const todayPath = (book?: string) => `/companion/today${book ? `?book_id=${book}` : ""}`;

/**
 * A link to a quotation is a visit, not reading: the saved place must not move because of it.
 * It ends when the reader comes to the saved place again.
 */
export const visitEnds = (from: number, savedPlace: number, now: number) =>
  from === savedPlace || (from < savedPlace ? now >= savedPlace : now <= savedPlace);

/**
 * A quotation that starts with the marks of the book gets no second pair. The server cuts a
 * quotation at its first and last word, so a mark at an edge can be lost: it comes back here.
 */
export function inMarks(quote: string): string {
  let open = 0;
  let lost = 0;
  for (const letter of quote) {
    if (letter === "“") open++;
    else if (letter === "”" && open) open--;
    else if (letter === "”") lost++;
  }
  const whole = "“".repeat(lost) + quote + "”".repeat(open);
  return whole.startsWith("“") ? whole : `“${whole}”`;
}

/** 75.4 gives "1:15". Before the sound is loaded, its length can be unknown. */
export function clock(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds) || seconds < 0) return "0:00";
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

/** Names of the last days, oldest first, so that the last one is `today`. */
export function lastDays(count: number, today: Date): string[] {
  const name = new Intl.DateTimeFormat("en-IN", { weekday: "long" });
  return Array.from({ length: count }, (_, index) =>
    name.format(
      new Date(today.getFullYear(), today.getMonth(), today.getDate() - (count - 1 - index), 12),
    ),
  );
}

/** A day without a time, as "Sunday, 3 January". It is the same day in each time zone. */
export function dayText(day: string): string {
  return new Intl.DateTimeFormat("en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  }).format(new Date(`${day}T00:00:00Z`));
}

const minutesText = (minutes: number) => `${minutes} ${minutes === 1 ? "minute" : "minutes"}`;

/** Only what happened. A week without reading is not a failure, so nothing here asks for more. */
export function weekText({ days, minutes }: Today["week"]): string {
  const read = days.filter(Boolean).length;
  if (read === 0) return "No reading in the last 7 days.";
  const on = `You read on ${read} of the last ${days.length} days`;
  return minutes > 0 ? `${on}, ${minutesText(minutes)} in all.` : `${on}.`;
}

export function planText(plan: Plan): string {
  const end = plan.ends_chapter ? "the end of" : "a stop in";
  return `${minutesText(plan.minutes)}, to ${end} ${plan.chapter_title}`;
}

/** All zones of this browser, and always the ones in use, which it may write in another way. */
export function timezones(inUse: string[]): string[] {
  const all =
    typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : [];
  return [...new Set([...all, ...inUse])].sort();
}

/** "Asia/Kolkata" is "Kolkata, Asia": the reader looks for the place first. */
export function zoneName(zone: string): string {
  const [area, ...place] = zone.replaceAll("_", " ").split("/");
  return place.length ? `${place.reverse().join(", ")}, ${area}` : area;
}

const canonical = (zone: string) => {
  try {
    return new Intl.DateTimeFormat("en", { timeZone: zone }).resolvedOptions().timeZone;
  } catch {
    return zone; // This browser does not know the zone.
  }
};

/** One zone can have two names, for example Asia/Calcutta and Asia/Kolkata. */
export const sameZone = (a: string, b: string) => canonical(a) === canonical(b);

/** A link from the server that may open in Telegram. Anything else is not a link to follow. */
export const isTelegramLink = (url: string) => /^https:\/\/(?:t\.me|telegram\.me)\//.test(url);
