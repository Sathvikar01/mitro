import type { Movement } from "./types";

export type Step = { passage_id: string; movement: Movement; idempotency_key: string };
export type SaveState = "saved" | "saving" | "failed";

type Send = (step: Step, closing: boolean) => Promise<void>;

/**
 * Saves the place in order. Steps of ordinary reading are merged, so scrolling makes few
 * requests. A jump is never merged, because the server must know that pages were skipped.
 */
export class ProgressQueue {
  private steps: Step[] = [];
  private timer: ReturnType<typeof setTimeout> | undefined;
  private running = false;

  constructor(
    private readonly send: Send,
    private readonly onState: (state: SaveState) => void,
    private readonly onSteps: (unsaved: Step[]) => void = () => undefined,
    private readonly wait = 700,
    private readonly retryWait = 5000,
  ) {}

  add(passage_id: string, movement: Movement) {
    const last = this.steps.at(-1);
    // The first step can be on its way to the server, so it must not change.
    const mergeable = last?.movement === "read" && !(this.running && this.steps.length === 1);
    if (mergeable && movement === "read") this.steps.pop();
    this.steps.push({ passage_id, movement, idempotency_key: crypto.randomUUID() });
    this.onSteps(this.steps);
    this.schedule(movement === "read" ? this.wait : 0);
  }

  retry = () => {
    if (this.steps.length) this.schedule(0);
  };

  /** The page closes: send everything now. The steps stay unsaved, because no reply comes. */
  close() {
    clearTimeout(this.timer);
    for (const step of this.steps) void this.send(step, true).catch(() => undefined);
    this.steps = [];
  }

  private schedule(delay: number) {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => void this.run(), delay);
  }

  private async run() {
    if (this.running) return;
    this.running = true;
    let failed = false;
    this.onState("saving");
    while (this.steps.length && !failed) {
      const step = this.steps[0];
      try {
        await this.send(step, false);
        if (this.steps[0] === step) {
          this.steps.shift();
          this.onSteps(this.steps);
        }
      } catch {
        failed = true;
      }
    }
    this.running = false;
    this.onState(failed ? "failed" : "saved");
    if (failed) this.schedule(this.retryWait);
  }
}
