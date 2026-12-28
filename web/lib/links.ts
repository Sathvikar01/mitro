import type { Memory, MemoryLink, Relation } from "./types";

export const LONGEST_NAME = 60; // The database refuses more.

export const RELATIONS: Record<Relation, { title: string; what: string }> = {
  same: { title: "Same idea", what: "The two say one thing" },
  different: { title: "Different view", what: "The two do not agree" },
  own: { title: "In my own words", what: "Give the link a name" },
};

/** A link as one of its two pages sees it. */
export type Linked = { link: MemoryLink; other: Memory };

export const nameOf = ({ relation, name }: MemoryLink) => name ?? RELATIONS[relation].title;

/** The links of each page, by the id of the page. */
export function linksOf(links: MemoryLink[]): Map<string, Linked[]> {
  const pages = new Map<string, Linked[]>();
  const add = (link: MemoryLink, page: Memory, other: Memory) =>
    pages.set(page.id, [...(pages.get(page.id) ?? []), { link, other }]);
  for (const link of links) {
    add(link, link.one, link.two);
    add(link, link.two, link.one);
  }
  return pages;
}
