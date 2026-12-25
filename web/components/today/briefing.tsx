"use client";

import { LoaderCircle, Pause, Play } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { getAudio, messageOf } from "@/lib/api";
import { clock, placeIn } from "@/lib/today";
import type { Briefing, BriefingPart } from "@/lib/types";

const PROOF =
  "underline decoration-transparent decoration-2 underline-offset-4 hover:decoration-haldi";

/** The briefing of the day: it can be heard, and every sentence shows where it comes from. */
export function BriefingView({ briefing }: { briefing: Briefing }) {
  return (
    <section aria-labelledby="briefing" className="border-rule mt-8 border-t pt-6">
      <h3 id="briefing" className="text-lg">
        Your briefing for today
      </h3>
      <Player briefing={briefing} />
      <ul className="mt-5 max-w-[38rem] space-y-4">
        {briefing.parts.map((part, index) => (
          <li key={index}>
            <p
              lang={briefing.language}
              className="font-book text-peacock text-[1.1875rem] leading-relaxed"
            >
              {part.text}
            </p>
            <Proof part={part} bookId={briefing.book_id} />
          </li>
        ))}
      </ul>
      <p className="text-ink-soft mt-5 text-[0.9375rem]">Written by AI. It can be wrong.</p>
    </section>
  );
}

/** Where one sentence comes from: the place, the book, the reader, or Serene alone. */
function Proof({ part, bookId }: { part: BriefingPart; bookId: string }) {
  const quiet = "text-ink-soft mt-1 text-[0.9375rem]";
  switch (part.kind) {
    case "place":
      return (
        <p className={quiet}>
          Your place:{" "}
          <Link href={placeIn(bookId, part.evidence.seq)} lang="en" className={PROOF}>
            {part.evidence.chapter_title}
          </Link>
        </p>
      );
    case "scene":
      return (
        <div className={quiet}>
          From the book:
          <ul>
            {part.evidence.quotes.map(({ seq, quote }) => (
              <li key={`${seq}${quote}`}>
                <Link
                  href={placeIn(bookId, seq)}
                  lang="en"
                  className={`font-book text-ink ${PROOF}`}
                >
                  “{quote}”
                </Link>
              </li>
            ))}
          </ul>
        </div>
      );
    case "memory":
      return (
        <p className={quiet}>
          <Link href={`/memory#${part.evidence.memory_id}`} className={PROOF}>
            <mark className="mark px-1">From your own words</mark>
          </Link>
        </p>
      );
    case "question":
      return <p className={quiet}>Serene’s question, from the pages you have read</p>;
    case "time":
      return (
        <p className={quiet}>
          Counted from {part.evidence.words.toLocaleString("en-IN")} words in the book
        </p>
      );
  }
}

function Player({ briefing }: { briefing: Briefing }) {
  const [state, setState] = useState<"idle" | "loading" | "playing">("idle");
  const [at, setAt] = useState(0);
  const [length, setLength] = useState(briefing.audio_seconds);
  const [problem, setProblem] = useState<string | null>(null);
  const player = useRef<HTMLAudioElement | null>(null);
  const here = useRef(true);

  useEffect(() => {
    here.current = true;
    return () => {
      here.current = false;
      if (player.current) {
        player.current.pause();
        URL.revokeObjectURL(player.current.src);
        player.current = null;
      }
    };
  }, []);

  async function play() {
    setProblem(null);
    if (!player.current) {
      setState("loading");
      try {
        const audio = await getAudio(`/companion/briefings/${briefing.id}/audio`);
        if (!here.current) return;
        const element = new Audio(URL.createObjectURL(audio));
        element.onplay = () => setState("playing");
        element.onpause = () => setState("idle");
        element.ontimeupdate = () => setAt(element.currentTime);
        element.ondurationchange = () => {
          if (Number.isFinite(element.duration)) setLength(element.duration);
        };
        player.current = element;
      } catch (error) {
        setProblem(messageOf(error));
        setState("idle");
        return;
      }
    }
    // A browser can refuse sound without a click. Then the button stays ready.
    await player.current.play().catch(() => setState("idle"));
  }

  const total = length ?? 0;
  const known = total > 0;
  return (
    <div className="mt-3">
      <div className="flex max-w-[38rem] items-center gap-3">
        <Button
          size="lg"
          className="h-11 px-4 text-base"
          disabled={state === "loading"}
          onClick={() => (state === "playing" ? player.current?.pause() : play())}
        >
          {state === "loading" ? (
            <LoaderCircle className="animate-spin" />
          ) : state === "playing" ? (
            <Pause />
          ) : (
            <Play />
          )}
          {state === "loading" ? "Preparing audio…" : state === "playing" ? "Pause" : "Listen"}
        </Button>
        <input
          type="range"
          aria-label="Place in the briefing"
          aria-valuetext={`${clock(at)} of ${clock(total)}`}
          min={0}
          max={known ? total : 1}
          step={0.1}
          value={Math.min(at, total)}
          // The sound is loaded with the first play. Before that, there is nothing to move in.
          disabled={!known || state === "loading" || (state === "idle" && at === 0)}
          onChange={(event) => {
            const next = Number(event.target.value);
            setAt(next);
            if (player.current) player.current.currentTime = next;
          }}
          className="accent-peacock min-w-0 flex-1"
        />
        {known && (
          <span className="text-ink-soft shrink-0 text-[0.9375rem] tabular-nums">
            {clock(at)} / {clock(total)}
          </span>
        )}
      </div>
      {problem && (
        <p role="alert" className="text-madder mt-2">
          {problem}
        </p>
      )}
    </div>
  );
}
