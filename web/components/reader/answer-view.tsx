"use client";

import { LoaderCircle, Pause, Play } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { messageOf } from "@/lib/api";
import { languageOf } from "@/lib/memory";
import { speechOf } from "@/lib/speech";
import type { AnswerKind, AnswerStatus, Citation, Language, UsedMemory } from "@/lib/types";

export type ShownAnswer = {
  id: string;
  status: AnswerStatus;
  kind: AnswerKind;
  answer: string;
  language: Language;
  citations: Citation[];
  memories: UsedMemory[];
};

export function AnswerView({
  shown,
  autoPlay = false,
  onCitation,
}: {
  shown: ShownAnswer;
  autoPlay?: boolean;
  onCitation: (citation: Citation) => void;
}) {
  const words = [shown.answer, ...shown.memories.map((m) => m.note)].join("\n");
  return (
    <div>
      <p
        lang={shown.language}
        className="font-book text-peacock text-[1.1875rem] leading-relaxed whitespace-pre-line"
      >
        {shown.answer}
      </p>
      <FromMemory memories={shown.memories} language={shown.language} />
      <Listen
        key={`${shown.id}\n${words}`}
        explanationId={shown.id}
        words={words}
        autoPlay={autoPlay}
      />
      {shown.citations.length > 0 && (
        <div className="mt-4">
          <h3 className="text-ink-soft text-[0.9375rem]">
            {shown.kind === "translation" ? "The original words" : "From the book"}
          </h3>
          <ul className="mt-1 space-y-2">
            {shown.citations.map((citation) => (
              <li key={`${citation.passage_id}${citation.quote}`}>
                <button
                  type="button"
                  lang="en"
                  onClick={() => onCitation(citation)}
                  className="font-book hover:decoration-haldi text-left underline decoration-transparent decoration-2 underline-offset-4"
                >
                  “{citation.quote}”
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/** What Mitro knows from the reader, apart from the book and from its own words. */
export function FromMemory({ memories, language }: { memories: UsedMemory[]; language: Language }) {
  const notes = memories.filter((memory) => memory.note);
  const wishes = memories.filter((memory) => !memory.note && memory.kind === "preference");
  if (!notes.length && !wishes.length) return null;
  return (
    <div className="mt-4">
      <h3 className="text-ink-soft text-[0.9375rem]">
        {notes.length > 0 ? "From your earlier reading" : "The way you asked for"}
      </h3>
      <ul className="mt-1 space-y-2">
        {[...notes, ...wishes].map((used) => (
          <li key={used.memory_id ?? used.event_id}>
            <Link
              href={used.memory_id ? `/memory#${used.memory_id}` : "/history"}
              lang={used.note ? language : languageOf(used.text)}
              className="hover:decoration-haldi underline decoration-transparent decoration-2 underline-offset-4"
            >
              {used.note ?? `You asked: ${used.text}`}
            </Link>
            {used.memory_id === null && (
              <p className="text-ink-soft text-[0.9375rem]">
                {[
                  new Date(used.created_at).toLocaleDateString("en-IN", {
                    day: "numeric",
                    month: "long",
                  }),
                  used.chapter_title,
                ]
                  .filter(Boolean)
                  .join(", ")}
              </p>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Listen({
  explanationId,
  words,
  autoPlay,
}: {
  explanationId: string;
  words: string;
  autoPlay: boolean;
}) {
  const [state, setState] = useState<"idle" | "loading" | "playing">("idle");
  const [problem, setProblem] = useState<string | null>(null);
  const player = useRef<HTMLAudioElement | null>(null);
  const wanted = useRef(true);

  async function play() {
    setProblem(null);
    if (!player.current) {
      setState("loading");
      try {
        const element = await speechOf(`/explanations/${explanationId}/audio`, words);
        element.onplay = () => setState("playing");
        element.onpause = () => setState("idle");
        element.onerror = () => {
          player.current = null;
          setState("idle");
          setProblem("The sound stopped. Read the text, or listen again.");
        };
        player.current = element;
      } catch (error) {
        setProblem(messageOf(error));
        setState("idle");
        return;
      }
    }
    if (!wanted.current) return;
    // A browser can refuse sound without a click. Then the button stays ready.
    await player.current.play().catch(() => setState("idle"));
  }

  const first = useRef(play);
  useEffect(() => {
    wanted.current = true;
    // The delay lets React's development double mount cancel the first, unused request.
    const timer = autoPlay ? setTimeout(() => void first.current(), 0) : undefined;
    return () => {
      clearTimeout(timer);
      wanted.current = false;
      if (player.current) {
        player.current.onplay = player.current.onpause = player.current.onerror = null;
        player.current.pause();
        player.current = null;
      }
    };
  }, [autoPlay]);

  return (
    <div className="mt-3">
      <Button
        variant="outline"
        size="lg"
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
      {problem && (
        <p role="alert" className="text-madder mt-2">
          {problem}
        </p>
      )}
    </div>
  );
}
