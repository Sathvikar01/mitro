import type { BriefingPart, Language, Plan } from "./types";
import { fill, wordsIn } from "./words";
import { SHARED, TODAY } from "./words/pages";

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

// The parts of the briefing, the most useful first: what happened, what you said, what you do now.
const WORTH: BriefingPart["kind"][] = [
  "scene",
  "memory",
  "plan",
  "question",
  "line",
  "progress",
  "time",
  "place",
];

/**
 * The parts to show at once, and the rest. The top of the page already says the place, so that
 * part only stays when there is nothing else. One part alone is not worth a "Show more".
 */
export function bestParts(parts: BriefingPart[]): { best: BriefingPart[]; rest: BriefingPart[] } {
  const news = parts.filter((part) => part.kind !== "place");
  if (news.length <= 3) return { best: news.length ? news : parts, rest: [] };
  const first = [...news].sort((a, b) => WORTH.indexOf(a.kind) - WORTH.indexOf(b.kind)).slice(0, 2);
  return {
    best: news.filter((part) => first.includes(part)),
    rest: news.filter((part) => !first.includes(part)),
  };
}

/** The dates of India in this language. */
export const localeOf = (language: Language) => [`${language}-IN`, "en-IN"];

/** Names of the last days, oldest first, so that the last one is `today`. */
export function lastDays(
  count: number,
  today: Date,
  language: Language = "en",
  weekday: "long" | "narrow" = "long",
): string[] {
  const name = new Intl.DateTimeFormat(localeOf(language), { weekday });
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

export function minutesText(minutes: number, language: Language = "en"): string {
  const { t } = wordsIn(SHARED, language);
  return minutes === 1 ? t.minute : fill(t.minutes, { count: minutes });
}

/** `here` is the title of the open chapter: the page already says it, so the plan does not. */
export function planText(plan: Plan, language: Language = "en", here?: string | null): string {
  const { t } = wordsIn(TODAY, language);
  const same = plan.chapter_title === here;
  const end = plan.ends_chapter ? (same ? t.endHere : t.planEnd) : same ? t.stopHere : t.planStop;
  return fill(end, {
    time: minutesText(plan.minutes, language),
    chapter: plan.chapter_title,
  });
}

// Many browsers still give the old name of a place.
const RENAMED: Record<string, string> = {
  Calcutta: "Kolkata",
  Katmandu: "Kathmandu",
  Rangoon: "Yangon",
  Saigon: "Ho Chi Minh",
  Kiev: "Kyiv",
};

/** "Asia/Calcutta" is "Kolkata (Asia)": the reader looks for the place first. */
export function zoneName(zone: string): string {
  const [area, ...place] = zone.replaceAll("_", " ").split("/");
  if (!place.length) return area;
  return `${place
    .map((name) => RENAMED[name] ?? name)
    .reverse()
    .join(", ")} (${area})`;
}

export type Zone = { value: string; label: string };

/** All zones of this browser by name. The one of this device and the one in use come first. */
export function zoneList(device: string, inUse: string): Zone[] {
  const all =
    typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : [];
  const named = (value: string): Zone => ({ value, label: zoneName(value) });
  const rest = all.map(named).sort((a, b) => a.label.localeCompare(b.label));
  const list = new Map<string, Zone>();
  for (const zone of [named(device), named(inUse), ...rest])
    if (!list.has(zone.label)) list.set(zone.label, zone);
  return [...list.values()];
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
