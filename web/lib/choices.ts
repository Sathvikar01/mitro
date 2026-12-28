/** How one choice ended. `saved` is what the server has now. */
export type Ended<T> = {
  saved: T;
  /** The reader did not choose again in the meantime. */
  last: boolean;
  error?: unknown;
};

/**
 * Saves the choices of one setting in their order. The server keeps the newest one, so a fast second
 * choice must not arrive first. After a failure the caller gets the last choice that was really
 * saved, and not one that was only on the screen.
 */
export function choices<T>() {
  let queue: Promise<unknown> = Promise.resolve();
  let saved: T;
  let waiting = 0;
  let newest = 0;
  return async (shown: T, next: T, save: (value: T) => Promise<unknown>): Promise<Ended<T>> => {
    if (waiting === 0) saved = shown; // Nothing is on its way, so the screen shows the truth.
    waiting += 1;
    const mine = ++newest;
    const own = queue.then(() => save(next));
    queue = own.catch(() => undefined);
    try {
      await own;
      saved = next;
      return { saved, last: mine === newest };
    } catch (error) {
      return { saved, last: mine === newest, error };
    } finally {
      waiting -= 1;
    }
  };
}
