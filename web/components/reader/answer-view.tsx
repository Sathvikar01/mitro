"use client";

import Link from "next/link";

import { VoicePlayer } from "@/components/voice/player";
import { getAudio } from "@/lib/api";
import { languageOf } from "@/lib/languages";
import { inMarks } from "@/lib/today";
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
  return (
    <div>
      <p
        lang={shown.language}
        className="font-book text-voice rise text-xl leading-relaxed whitespace-pre-line"
      >
        {shown.answer}
      </p>
      <FromMemory memories={shown.memories} language={shown.language} />
      <VoicePlayer
        load={() => getAudio(`/explanations/${shown.id}/audio`)}
        name="Listen"
        place="Place in the answer"
        autoPlay={autoPlay}
        className="mt-5"
      />
      {shown.citations.length > 0 && (
        <div className="mt-6">
          <h3 className="text-soft text-small">
            {shown.kind === "translation" ? "The original words" : "From the book"}
          </h3>
          <ul className="mt-1 space-y-2">
            {shown.citations.map((citation) => (
              <li key={`${citation.passage_id}${citation.quote}`}>
                <button
                  type="button"
                  lang="en"
                  onClick={() => onCitation(citation)}
                  className="font-book hover:bg-mark -mx-2 rounded-md px-2 py-1 text-left text-lg transition-colors"
                >
                  {inMarks(citation.quote)}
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
    <div className="mt-6">
      <h3 className="text-soft text-small">
        {notes.length > 0 ? "From your earlier reading" : "The way you asked for"}
      </h3>
      <ul className="mt-1 space-y-2">
        {[...notes, ...wishes].map((used) => (
          <li key={used.memory_id ?? used.event_id}>
            <Link
              href={used.memory_id ? `/memory#${used.memory_id}` : "/history"}
              lang={used.note ? language : languageOf(used.text)}
              className="link"
            >
              {used.note ?? `You asked: ${used.text}`}
            </Link>
            {used.memory_id === null && (
              <p className="text-soft text-small">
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
