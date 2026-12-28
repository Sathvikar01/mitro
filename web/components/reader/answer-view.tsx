"use client";

import { VoicePlayer } from "@/components/voice/player";
import { getAudio } from "@/lib/api";
import { inMarks } from "@/lib/today";
import type { AnswerKind, AnswerStatus, Citation, Language, UsedMemory } from "@/lib/types";

import { FromMemory } from "./from-memory";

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
  onChanged,
}: {
  shown: ShownAnswer;
  autoPlay?: boolean;
  onCitation: (citation: Citation) => void;
  /** The reader changed a memory behind the answer. */
  onChanged?: () => void;
}) {
  return (
    <div>
      <p
        lang={shown.language}
        className="font-book text-voice rise text-xl leading-relaxed whitespace-pre-line"
      >
        {shown.answer}
      </p>
      <FromMemory memories={shown.memories} language={shown.language} onChanged={onChanged} />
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
