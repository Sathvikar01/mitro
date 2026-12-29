import type { Moment } from "./types";

/** What an earlier thought is to the page. Fixed words: the reader's own words say the rest. */
export const FRAMES: Record<Moment["relation"], string> = {
  answers: "You asked this before.",
  echoes: "You noticed this before.",
  against: "You saw this differently before.",
};

export type Spot = { seq: number; chapter: number };

const STEP = 8; // Passages between two questions to the server.
const LEAP = 24; // About two screens. Nobody reads that between two stops of the page.

/** Where the reader came by reading, and where it is time to ask for an earlier thought. */
export class Trail {
  private from: number;
  private asked: number[] = [];
  private chapters = new Set<number>();

  constructor(private at: Spot) {
    this.from = at.seq;
  }

  /** A link, the contents or a search. The reader did not read the way to this place. */
  jump(spot: Spot) {
    this.at = spot;
    this.from = spot.seq;
  }

  /** The reader stays at a place. True when this is the time to ask, one time for each place. */
  read(spot: Spot): boolean {
    const before = this.at;
    if (spot.seq - before.seq > LEAP) {
      this.jump(spot);
      return false;
    }
    this.at = spot;
    const arrived = spot.chapter > before.chapter && !this.chapters.has(spot.chapter);
    const far =
      spot.seq - this.from >= STEP && this.asked.every((seq) => Math.abs(seq - spot.seq) >= STEP);
    if (!arrived && !far) return false;
    this.chapters.add(spot.chapter);
    this.asked.push(spot.seq);
    this.from = spot.seq;
    return true;
  }
}
