import type { Insight, Said, UsedMemory } from "./types";

export const TITLES: Record<Insight["kind"], string> = {
  thread: "An idea that you return to",
  change: "How your view changed",
};

/** The server gives the newest one first. */
export const newestUnseen = (insights: Insight[] | undefined) =>
  insights?.find((insight) => !insight.seen);

export const unseenIds = (insights: Insight[]) =>
  insights.filter((insight) => !insight.seen).map(({ id }) => id);

export const asSeen = (insights: Insight[], ids: string[]) =>
  insights.map((insight) => (ids.includes(insight.id) ? { ...insight, seen: true } : insight));

export const without = (insights: Insight[], id: string) =>
  insights.filter((insight) => insight.id !== id);

/** The places of the same idea, but not the memory itself or the one that stands under "Before". */
export function otherPlaces({ memory_id, thread, earlier }: UsedMemory): Said[] {
  return (thread?.pages ?? []).filter(
    (page) => page.memory_id !== memory_id && page.memory_id !== earlier?.memory_id,
  );
}
