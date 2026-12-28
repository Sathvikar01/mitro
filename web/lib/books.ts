import type { Edition } from "./types";

const day = { day: "numeric", month: "long", year: "numeric" } as const;
const minute = { ...day, hour: "numeric", minute: "2-digit" } as const;

function groupBy(books: Edition[], key: (book: Edition) => string): Map<string, Edition[]> {
  const groups = new Map<string, Edition[]>();
  for (const book of books) groups.set(key(book), [...(groups.get(key(book)) ?? []), book]);
  return groups;
}

/** A name for each book that no other book in the list has. Two editions can share a title. */
export function bookNames(books: Edition[]): Map<string, string> {
  const added = (book: Edition, format: Intl.DateTimeFormatOptions) =>
    `added ${new Intl.DateTimeFormat("en-IN", format).format(new Date(book.created_at))}`;
  // Each step says a little more. The first one that differs from the others is enough.
  const steps: ((book: Edition) => string | null)[] = [
    (book) => book.author,
    (book) => book.edition_label,
    (book) => added(book, day),
    (book) => added(book, minute),
  ];
  const names = new Map<string, string>();
  const name = (same: Edition[], known: string, rest: typeof steps) => {
    const [step, ...later] = rest;
    if (same.length === 1) names.set(same[0].id, known);
    else if (!step) same.forEach(({ id }, i) => names.set(id, `${known} (${i + 1})`));
    else {
      const groups = groupBy(same, (book) => step(book) ?? "");
      if (groups.size === 1) return name(same, known, later);
      for (const [more, group] of groups)
        name(group, [known, more].filter(Boolean).join(", "), later);
    }
  };
  for (const [title, same] of groupBy(books, (book) => book.title)) name(same, title, steps);
  return names;
}
