"use client";

import { BackIcon } from "@/components/icons";
import { VoicePlayer } from "@/components/voice/player";
import { getAudio } from "@/lib/api";
import { inMarks } from "@/lib/today";
import type { AnswerKind, AnswerStatus, Citation, Language, UsedMemory } from "@/lib/types";
import { useWords } from "@/lib/words";
import { READER } from "@/lib/words/reader";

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

/** The answer, then at once the words of the book that prove it, then the voice. */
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
  const { t, lang } = useWords(READER);
  return (
    <div>
      <p lang={shown.language} className="font-book text-voice rise text-lead whitespace-pre-line">
        {shown.answer}
      </p>
      {shown.citations.length > 0 && (
        <div className="mt-4">
          <h3 lang={lang} className="text-soft text-sm font-medium">
            {shown.kind === "translation" ? t.original : t.fromBook}
          </h3>
          <ul className="mt-2 space-y-2">
            {shown.citations.map((citation) => (
              <li key={`${citation.passage_id}${citation.quote}`}>
                <button
                  type="button"
                  lang="en"
                  onClick={() => onCitation(citation)}
                  title={t.goToPassage}
                  className="font-book bg-wash hover:bg-mark flex min-h-11 w-full items-center justify-between gap-3 rounded-lg px-3 py-2.5 text-left transition-colors"
                >
                  {inMarks(citation.quote)}
                  <BackIcon className="text-voice size-4 rotate-[135deg]" />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <FromMemory memories={shown.memories} language={shown.language} onChanged={onChanged} />
      <VoicePlayer
        load={() => getAudio(`/explanations/${shown.id}/audio`)}
        name={t.listen}
        place={t.placeInAnswer}
        language={lang}
        autoPlay={autoPlay}
        className="mt-6"
      />
    </div>
  );
}
