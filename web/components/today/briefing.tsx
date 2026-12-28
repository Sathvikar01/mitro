"use client";

import Link from "next/link";
import { type CSSProperties, useState } from "react";
import { toast } from "sonner";

import { CorrectMemory, correctMemory } from "@/components/correct-memory";
import { LoadingIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { VoicePlayer } from "@/components/voice/player";
import { get, getAudio, messageOf } from "@/lib/api";
import { inMarks, placeIn } from "@/lib/today";
import type { Briefing, BriefingPart, Memory } from "@/lib/types";

const PROOF = "link";

/**
 * The briefing of the day: it can be heard or read, every sentence shows where it comes from, and
 * it ends at the saved place in the book.
 */
export function BriefingView({
  briefing,
  onHide,
  onStory,
  onChanged,
}: {
  briefing: Briefing;
  onHide: () => void;
  /** Asks for the story part at a new place. It fails with a reason that the reader can read. */
  onStory: () => Promise<Briefing>;
  /** Something behind the briefing changed, so the server makes a new one. */
  onChanged: () => void;
}) {
  const [correcting, setCorrecting] = useState<Memory | null>(null);
  const [story, setStory] = useState<"idle" | "writing">("idle");
  const [problem, setProblem] = useState<string | null>(null);

  async function addStory() {
    setStory("writing");
    setProblem(null);
    try {
      const next = await onStory();
      if (next.story !== "ready")
        setProblem("Mitro could not write a story part that your pages prove.");
    } catch (error) {
      setProblem(messageOf(error));
    }
    setStory("idle");
  }

  /** The sentence here is new, so the reader has to see the memory behind it. */
  async function open(memoryId: string) {
    try {
      setCorrecting(await get<Memory>(`/memories/${memoryId}`));
    } catch (error) {
      toast.error(messageOf(error));
    }
  }

  async function correct(text: string, key: string) {
    let made: string;
    try {
      made = await correctMemory(correcting!.id, text, key);
    } catch (error) {
      toast.error(messageOf(error));
      return null;
    }
    toast("Mitro now uses your version");
    onChanged();
    return made;
  }

  return (
    <section aria-labelledby="briefing" className="pt-16 lg:pt-24">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        <h3 id="briefing" tabIndex={-1} className="display text-title outline-none">
          Your briefing
        </h3>
        <Button variant="ghost" className="-mx-5" onClick={onHide}>
          Hide for today
        </Button>
      </div>
      <VoicePlayer
        load={() => getAudio(`/companion/briefings/${briefing.id}/audio`)}
        name="Listen"
        place="Place in the briefing"
        length={briefing.audio_seconds}
        onGone={onChanged} // The briefing changed in another tab. The new one takes its place.
        className="mt-8 max-w-[40rem]"
      />
      <ul className="mt-10 space-y-7 lg:space-y-5">
        {briefing.parts.map((part, index) => (
          <li
            key={index}
            className="rise grid gap-x-16 gap-y-1.5 lg:grid-cols-[minmax(0,40rem)_minmax(0,1fr)] lg:items-baseline"
            style={{ "--i": index + 1 } as CSSProperties}
          >
            <p
              lang={briefing.language}
              className="font-book text-voice text-[clamp(1.25rem,0.6vw+1.1rem,1.5rem)] leading-[1.5] text-pretty"
            >
              {part.text}
            </p>
            <Proof part={part} bookId={briefing.book_id} onCorrect={(id) => void open(id)} />
          </li>
        ))}
      </ul>
      <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">
        {briefing.story === "available" && (
          <Button variant="outline" disabled={story === "writing"} onClick={addStory}>
            {story === "writing" && <LoadingIcon />}
            {story === "writing" ? "Writing the last scene…" : "Add the last scene"}
          </Button>
        )}
        <p className="text-soft text-small">Written by AI. It can be wrong.</p>
      </div>
      {problem && (
        <p role="alert" className="text-brick mt-3">
          {problem}
        </p>
      )}
      <CorrectMemory
        key={correcting?.id}
        memory={correcting}
        onClose={() => setCorrecting(null)}
        onSave={correct}
      />
    </section>
  );
}

/** Where one sentence comes from: the place, the book, the reader, or Mitro alone. */
function Proof({
  part,
  bookId,
  onCorrect,
}: {
  part: BriefingPart;
  bookId: string;
  onCorrect: (memoryId: string) => void;
}) {
  const quiet = "text-soft text-small";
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
    case "line":
      return (
        <div className={quiet}>
          From the book:
          <ul>
            {part.evidence.quotes.map(({ seq, quote }) => (
              <li key={`${seq}${quote}`}>
                <Link href={placeIn(bookId, seq)} lang="en" className={`font-book ${PROOF}`}>
                  {inMarks(quote)}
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
            From your own words
          </Link>
          <button
            type="button"
            className="link tap ml-4"
            onClick={() => onCorrect(part.evidence.memory_id)}
          >
            Correct this
          </button>
        </p>
      );
    case "question":
      return <p className={quiet}>Mitro’s question, from the pages you have read</p>;
    case "progress":
      return <p className={quiet}>Counted from your place in the book</p>;
    case "plan":
      return (
        <p className={quiet}>
          {part.evidence.words_left.toLocaleString("en-IN")} words are left in this chapter.{" "}
          {part.evidence.asked ? (
            <>You asked for {part.evidence.minutes} minutes today.</>
          ) : (
            <Link href="/settings" className={PROOF}>
              Your time is {part.evidence.minutes} minutes a day. Change it
            </Link>
          )}
        </p>
      );
    case "time":
      return (
        <p className={quiet}>
          Counted from {part.evidence.words.toLocaleString("en-IN")} words in the book
        </p>
      );
  }
}
