import { openAudio } from "./api";

const TYPE = "audio/mpeg";
const KEPT = 8;

const made = new Map<string, HTMLAudioElement>();

/**
 * The speech of an answer. It can play before all of it is here, when the browser supports that.
 * The same words are not made again while the page is open. `words` changes when the reader deletes
 * a memory that the answer used.
 */
export async function speechOf(path: string, words: string): Promise<HTMLAudioElement> {
  const key = `${path}\n${words}`;
  const known = made.get(key);
  if (known && !known.error) {
    known.currentTime = 0;
    return known;
  }
  const element = await load(await openAudio(path));
  made.set(key, element);
  for (const [old, audio] of made) {
    if (made.size <= KEPT) break;
    made.delete(old);
    URL.revokeObjectURL(audio.src);
  }
  return element;
}

/** The next reader on this computer must not find the speech of this one. */
export function forgetSpeech() {
  for (const audio of made.values()) {
    audio.pause();
    URL.revokeObjectURL(audio.src);
  }
  made.clear();
}

async function load(response: Response): Promise<HTMLAudioElement> {
  const inParts = "MediaSource" in globalThis && MediaSource.isTypeSupported(TYPE);
  if (!inParts || !response.body) {
    return new Audio(URL.createObjectURL(await response.blob()));
  }
  const media = new MediaSource();
  const body = response.body;
  media.addEventListener("sourceopen", () => void fill(media, body), { once: true });
  return new Audio(URL.createObjectURL(media));
}

async function fill(media: MediaSource, body: ReadableStream<Uint8Array<ArrayBuffer>>) {
  try {
    const buffer = media.addSourceBuffer(TYPE);
    const reader = body.getReader();
    for (let part = await reader.read(); !part.done; part = await reader.read()) {
      const added = new Promise((resolve) =>
        buffer.addEventListener("updateend", resolve, { once: true }),
      );
      buffer.appendBuffer(part.value);
      await added;
    }
    media.endOfStream();
  } catch {
    // The connection stopped in the middle. The player then reports an error.
    if (media.readyState === "open") media.endOfStream("network");
  }
}
