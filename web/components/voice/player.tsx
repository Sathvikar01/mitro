"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";

import { LoadingIcon, PauseIcon, PlayIcon } from "@/components/icons";
import { needsAccount } from "@/components/reader/limit";
import { ApiError, messageOf } from "@/lib/api";
import { briefingWords, problemIn } from "@/lib/briefing-words";
import { clock } from "@/lib/today";
import type { Language } from "@/lib/types";

import { BARS, Waterline } from "./waterline";

// The first page of the site has this player too. It must not load the words of the reader.
const AccountLink = dynamic(() =>
  import("@/components/reader/account-link").then((file) => file.AccountLink),
);

/** The loudness of the sound, in as many parts as the line has bars. */
async function peaksOf(audio: Blob): Promise<number[] | null> {
  try {
    const context = new OfflineAudioContext(1, 1, 22_050);
    const sound = (await context.decodeAudioData(await audio.arrayBuffer())).getChannelData(0);
    const size = Math.floor(sound.length / BARS);
    const loud = Array.from({ length: BARS }, (_, bar) => {
      let sum = 0;
      for (let i = bar * size; i < (bar + 1) * size; i += 8) sum += sound[i] ** 2;
      return Math.sqrt(sum / (size / 8));
    });
    const top = Math.max(...loud);
    return top > 0 ? loud.map((value) => Math.max(0.08, value / top)) : null;
  } catch {
    return null; // The line is only a picture of the sound. The sound can still play.
  }
}

/** Mitro's voice: one player for the briefing, for an answer and for the example. */
export function VoicePlayer({
  load,
  name,
  place = "Place in the sound",
  length: known = null,
  autoPlay = false,
  language = "en",
  onListen,
  onGone,
  className = "",
}: {
  /** Asks for the sound. It runs with the first play only. */
  load: () => Promise<Blob>;
  /** What the button plays, for example "Listen". */
  name: string;
  /** The name of the slider. */
  place?: string;
  length?: number | null;
  autoPlay?: boolean;
  /** The language of the words around the sound, not of the sound. */
  language?: Language;
  /** The reader asks to hear it, before the sound comes. */
  onListen?: () => void;
  /** The server does not have this sound now. */
  onGone?: () => void;
  className?: string;
}) {
  const words = briefingWords(language);
  const [state, setState] = useState<"idle" | "loading" | "playing">("idle");
  const [at, setAt] = useState(0);
  const [length, setLength] = useState(known);
  const [peaks, setPeaks] = useState<number[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [limited, setLimited] = useState(false);
  const player = useRef<HTMLAudioElement | null>(null);
  const here = useRef(true);

  async function play() {
    setProblem(null);
    if (!player.current) {
      setState("loading");
      try {
        const audio = await load();
        if (!here.current) return;
        void peaksOf(audio).then((found) => here.current && setPeaks(found));
        const element = new Audio(URL.createObjectURL(audio));
        element.onplay = () => setState("playing");
        element.onpause = () => setState("idle");
        element.ontimeupdate = () => setAt(element.currentTime);
        element.ondurationchange = () => {
          if (Number.isFinite(element.duration)) setLength(element.duration);
        };
        player.current = element;
      } catch (error) {
        if (!here.current) return;
        setState("idle");
        if (onGone && error instanceof ApiError && error.status === 404) onGone();
        else {
          setLimited(needsAccount(error));
          setProblem(needsAccount(error) ? messageOf(error) : problemIn(language, error));
        }
        return;
      }
    }
    // A browser can refuse sound without a click. Then the button stays ready.
    await player.current.play().catch(() => setState("idle"));
  }

  const first = useRef(play);
  useEffect(() => {
    here.current = true;
    // The delay lets React's development double mount cancel the first, unused request.
    const timer = autoPlay ? setTimeout(() => void first.current(), 0) : undefined;
    return () => {
      clearTimeout(timer);
      here.current = false;
      if (player.current) {
        player.current.pause();
        URL.revokeObjectURL(player.current.src);
        player.current = null;
      }
    };
  }, [autoPlay]);

  const total = length ?? 0;
  const ready = total > 0 && state !== "loading" && (state === "playing" || at > 0);
  const label = state === "loading" ? words.loading : state === "playing" ? words.pause : name;
  return (
    <div lang={language} className={className}>
      <div className="flex items-center gap-4">
        <button
          type="button"
          aria-label={label}
          // Not "disabled": that would take the keyboard focus away while the sound loads.
          aria-disabled={state === "loading"}
          onClick={() => {
            if (state === "playing") player.current?.pause();
            else if (state === "idle") {
              onListen?.();
              void play();
            }
          }}
          className="bg-aqua text-on-aqua hover:bg-teal hover:text-on-teal wet:bg-leaf wet:text-ink wet:hover:bg-teal wet:hover:text-on-teal grid size-13 shrink-0 place-items-center rounded-full transition-[background-color,color,transform] duration-200 ease-out active:scale-90"
        >
          {state === "loading" ? (
            <LoadingIcon className="size-6" />
          ) : state === "playing" ? (
            <PauseIcon className="size-6" />
          ) : (
            <PlayIcon className="size-6" />
          )}
        </button>
        <div className="min-w-0 flex-1">
          <div className="has-focus-visible:outline-ring relative rounded-sm has-focus-visible:outline-2 has-focus-visible:outline-offset-4">
            <Waterline
              line={
                state === "loading"
                  ? { mode: "thinking" }
                  : { mode: "speaking", peaks, progress: total ? at / total : 0 }
              }
            />
            <input
              type="range"
              aria-label={place}
              aria-valuetext={words.at(clock(at), clock(total))}
              min={0}
              max={total || 1}
              step={0.1}
              value={Math.min(at, total)}
              // The sound is loaded with the first play. Before that, there is nothing to move in.
              disabled={!ready}
              onChange={(event) => {
                const next = Number(event.target.value);
                setAt(next);
                if (player.current) player.current.currentTime = next;
              }}
              className="absolute inset-0 m-0 h-full w-full cursor-pointer opacity-0 disabled:cursor-default"
            />
          </div>
          <p role="status" className="sr-only">
            {state === "loading" && label}
          </p>
          <p
            aria-hidden
            className="text-soft wet:text-current flex flex-wrap justify-between gap-x-3 text-sm tabular-nums"
          >
            <span>{state === "playing" ? words.speaks : label}</span>
            {total > 0 && (
              <span>
                {clock(at)} / {clock(total)}
              </span>
            )}
          </p>
        </div>
      </div>
      {problem && (
        <div role="alert" className="text-brick wet:text-current mt-3">
          <p>
            {problem} {!limited && words.readInstead}
          </p>
          {limited && <AccountLink className="mt-3" />}
        </div>
      )}
    </div>
  );
}
