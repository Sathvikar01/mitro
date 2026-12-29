"use client";

import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { CorrectMemory } from "@/components/correct-memory";
import { DownIcon, LoadingIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Refusal } from "@/components/ui/refusal";
import { get } from "@/lib/api";
import { type BriefingWords, briefingWords, problemIn } from "@/lib/briefing-words";
import { languageOf } from "@/lib/languages";
import { correctMemory } from "@/lib/memory-actions";
import { bestParts, inMarks, placeIn } from "@/lib/today";
import type { Briefing, BriefingPart, Memory } from "@/lib/types";
import { useWords } from "@/lib/words";
import { TODAY } from "@/lib/words/pages";

const PROOF = "link tap inline-block";

/**
 * The briefing of the day: it can be heard or read, every sentence shows where it comes from, and
 * it ends at the saved place in the book. The words around it are in its language.
 */
export function BriefingView({
  briefing,
  all,
  onAll,
  onHide,
  onStory,
  onChanged,
}: {
  briefing: Briefing;
  /** Every part, in the order that the voice speaks them. */
  all: boolean;
  onAll: (all: boolean) => void;
  onHide: () => void;
  /** Asks for the story part at a new place. It fails with a reason that the reader can read. */
  onStory: () => Promise<Briefing>;
  /** Something behind the briefing changed, so the server makes a new one. */
  onChanged: () => void;
}) {
  const { language } = briefing;
  const words = briefingWords(language);
  const [correcting, setCorrecting] = useState<Memory | null>(null);
  const [story, setStory] = useState<"idle" | "writing">("idle");
  const [problem, setProblem] = useState<unknown>(null);
  const { t, lang } = useWords(TODAY);
  const { best, rest } = bestParts(briefing.parts);

  async function addStory() {
    setStory("writing");
    setProblem(null);
    try {
      const next = await onStory();
      if (next.story !== "ready") setProblem(words.noScene);
    } catch (error) {
      setProblem(error);
    }
    setStory("idle");
  }

  /** The sentence here is new, so the reader has to see the memory behind it. */
  async function open(memoryId: string) {
    try {
      setCorrecting(await get<Memory>(`/memories/${memoryId}`));
    } catch (error) {
      toast.error(<span lang={language}>{problemIn(language, error)}</span>);
    }
  }

  async function correct(text: string, key: string) {
    let made: string;
    try {
      made = await correctMemory(correcting!.id, text, key);
    } catch (error) {
      toast.error(<span lang={language}>{problemIn(language, error)}</span>);
      return null;
    }
    toast(<span lang={language}>{words.saved}</span>);
    onChanged();
    return made;
  }

  return (
    <section lang={language} aria-labelledby="briefing" className="min-w-0">
      <div className="flex items-center justify-between gap-x-4">
        <h2 id="briefing" tabIndex={-1} className="display text-title outline-none">
          {words.title}
        </h2>
        <Button variant="ghost" className="-mr-3 px-3 text-sm" onClick={onHide}>
          {words.hide}
        </Button>
      </div>
      <ul className="mt-3 space-y-4">
        {(all ? briefing.parts : best).map((part) => (
          <li key={part.kind + part.text}>
            <p className="font-book text-voice text-lead text-pretty">
              <Sentence part={part} />
            </p>
            <Proof
              part={part}
              bookId={briefing.book_id}
              words={words}
              onCorrect={(id) => void open(id)}
            />
          </li>
        ))}
      </ul>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-x-4">
        <div className="-ml-3 flex flex-wrap items-center gap-x-2 empty:hidden">
          {(all || rest.length > 0) && (
            <Button
              variant="ghost"
              lang={lang}
              className="px-3 text-sm"
              aria-expanded={all}
              onClick={() => onAll(!all)}
            >
              {all ? t.less : t.more}
              <DownIcon className={`size-4 transition-transform ${all ? "rotate-180" : ""}`} />
            </Button>
          )}
          {briefing.story === "available" && (
            <Button
              variant="ghost"
              className="px-3 text-sm"
              disabled={story === "writing"}
              onClick={addStory}
            >
              {story === "writing" && <LoadingIcon />}
              {story === "writing" ? words.writing : words.addScene}
            </Button>
          )}
        </div>
        <p className="text-soft text-sm">{words.byAi}</p>
      </div>
      {typeof problem === "string" ? (
        <p role="alert" className="text-brick mt-3">
          {problem}
        </p>
      ) : (
        <Refusal error={problem} className="mt-3" />
      )}
      <CorrectMemory
        key={correcting?.id}
        memory={correcting}
        language={language}
        onClose={() => setCorrecting(null)}
        onSave={correct}
      />
    </section>
  );
}

/** A sentence, with the words that it repeats marked in their own language. */
function Sentence({ part }: { part: BriefingPart }) {
  const quoted = part.kind === "memory" || part.kind === "line";
  const [, before, quote, after] = (quoted && /^([^“]*“)([^]*)(”[^”]*)$/.exec(part.text)) || [];
  if (!quote) return part.text;
  return (
    <>
      {before}
      <span lang={languageOf(quote)}>{quote}</span>
      {after}
    </>
  );
}

/** Where one sentence comes from: the place, the book, the reader, or Mitro alone. */
function Proof({
  part,
  bookId,
  words,
  onCorrect,
}: {
  part: BriefingPart;
  bookId: string;
  words: BriefingWords;
  onCorrect: (memoryId: string) => void;
}) {
  const quiet = "text-soft mt-1 text-sm leading-6";
  switch (part.kind) {
    case "place":
      return (
        <p className={quiet}>
          {words.place}{" "}
          <Link href={placeIn(bookId, part.evidence.seq)} lang="en" className={PROOF}>
            {part.evidence.chapter_title}
          </Link>
        </p>
      );
    case "scene":
    case "line":
      return (
        <details className={`group ${quiet}`}>
          <summary className="tap hover:text-ink flex w-fit cursor-pointer list-none items-center gap-1 [&::-webkit-details-marker]:hidden">
            {words.book}
            <DownIcon className="size-4 transition-transform group-open:rotate-180" />
          </summary>
          <ul className="mt-1 space-y-1">
            {part.evidence.quotes.map(({ seq, quote }) => (
              <li key={`${seq}${quote}`}>
                <Link href={placeIn(bookId, seq)} lang="en" className="font-book link text-base">
                  {inMarks(quote)}
                </Link>
              </li>
            ))}
          </ul>
        </details>
      );
    case "memory":
      return (
        <p className={quiet}>
          <Link href={`/memory#${part.evidence.memory_id}`} className={PROOF}>
            {words.own}
          </Link>
          <Button
            variant="ghost"
            className="-my-2.5 ml-1 px-3 text-sm font-normal"
            onClick={() => onCorrect(part.evidence.memory_id)}
          >
            {words.correct}
          </Button>
        </p>
      );
    case "question":
      return <p className={quiet}>{words.question}</p>;
    case "progress":
      return <p className={quiet}>{words.progress}</p>;
    case "plan":
      return (
        <p className={quiet}>
          {words.left(part.evidence.words_left.toLocaleString("en-IN"))}{" "}
          {part.evidence.asked ? (
            words.asked(part.evidence.minutes)
          ) : (
            <Link href="/settings" className={PROOF}>
              {words.daily(part.evidence.minutes)}
            </Link>
          )}
        </p>
      );
    case "time":
      return <p className={quiet}>{words.counted(part.evidence.words.toLocaleString("en-IN"))}</p>;
  }
}
