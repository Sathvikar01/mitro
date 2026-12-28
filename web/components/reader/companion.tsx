"use client";

import { useEffect, useRef, useState } from "react";
import useSWR from "swr";

import { CloseIcon } from "@/components/icons";
import { LanguageChoice } from "@/components/language-choice";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import {
  Heard,
  SpeakButton,
  useVoice,
  VoiceProblem,
  VoiceStage,
} from "@/components/voice/recorder";
import { Waterline } from "@/components/voice/waterline";
import { messageOf, send } from "@/lib/api";
import { LANGUAGES, languageOf } from "@/lib/languages";
import { RetryKey } from "@/lib/retry-key";
import type { Answer, Citation, Language, PickedText, Profile } from "@/lib/types";

import { AnswerView } from "./answer-view";

export type Preset = "explain" | "translate";

type Props = {
  bookId: string;
  sessionId: string | null;
  picked: PickedText | null;
  preset: Preset | null;
  /** Set when the reader jumped past the part they read. */
  boundary: { chapter: string; onRead: () => void } | null;
  /** The answer in the panel, or null when the reader starts another question. */
  onAnswer: (explanationId: string | null) => void;
  onCitation: (citation: Citation) => void;
  onClose: () => void;
};

const PRESET_TEXT: Record<Preset, string> = {
  explain: "Explain this passage.",
  translate: "Translate this passage.",
};

type Asked = { text: string; voice: boolean };
type Failed = { question: Asked; use: Preset; into: Language };

/** One question about the book, by voice or typing, and its answer. It is not a chat. */
export function Companion(props: Props) {
  const { bookId, sessionId, picked, preset, boundary, onAnswer, onCitation, onClose } = props;
  const { data: me } = useSWR<Profile>("/me");
  const language = me?.answer_language ?? "en";
  const [text, setText] = useState("");
  const [stage, setStage] = useState<"compose" | "asking" | "answered">("compose");
  const [asked, setAsked] = useState<Asked | null>(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  // Explain and Translate have no words in the field, so a second try needs its own button.
  const [failed, setFailed] = useState<Failed | null>(null);
  const keys = useRef(new RetryKey());
  const field = useRef<HTMLTextAreaElement>(null);
  const voice = useVoice({
    bookId,
    sessionId,
    field,
    onWords: setText,
    onStart: () => report(null),
  });
  const { heard } = voice;
  const pickLanguage = preset === "translate" && language === "en";

  function report(message: string | null, again: Failed | null = null) {
    setProblem(message);
    setFailed(again);
  }

  async function ask(question: Asked, use: Preset | null, into: Language) {
    report(null);
    voice.settle();
    setAsked(question);
    setStage("asking");
    const content = {
      question: question.text,
      answer_language: into,
      input_mode: question.voice ? "voice" : "text",
      selections: picked?.selections ?? [],
      preset: use,
      transcript_event_id: question.voice ? heard?.transcript_event_id : null,
    };
    try {
      const reply = await send<Answer>("POST", `/books/${bookId}/questions`, {
        body: { ...content, session_id: sessionId, idempotency_key: keys.current.for(content) },
      });
      keys.current.done();
      setAnswer(reply);
      setStage("answered");
      onAnswer(reply.explanation_event_id);
    } catch (error) {
      report(messageOf(error), use && { question, use, into });
      setStage("compose");
    }
  }

  // Explain and Translate need no typing, so they start when the panel opens.
  const autoAsk = useRef(() => {});
  useEffect(() => {
    autoAsk.current = () => {
      if (preset && me && !pickLanguage && stage === "compose" && !asked) {
        void ask({ text: PRESET_TEXT[preset], voice: false }, preset, language);
      }
    };
  });
  useEffect(() => {
    const timer = setTimeout(() => autoAsk.current(), 0);
    return () => clearTimeout(timer);
  }, [me]);

  const speaking = voice.recording || voice.writing;
  const submit = () => {
    const question = text.trim();
    if (question.length < 2) {
      report("Type a question first.");
      return;
    }
    void ask({ text: question, voice: heard !== null }, null, language);
  };

  return (
    <section
      aria-label="Ask Mitro"
      className="bg-leaf min-[70rem]:rise p-6 min-[70rem]:rounded-xl min-[70rem]:shadow-(--lift)"
    >
      <div className="flex items-start gap-3">
        {picked ? (
          <blockquote lang="en" className="font-book line-clamp-3 flex-1 text-lg">
            <span className="mark" data-pending="true">
              {picked.quote}
            </span>
          </blockquote>
        ) : (
          <h2 className="display text-title flex-1">Ask about what you have read</h2>
        )}
        <Button
          variant="ghost"
          size="icon"
          aria-label="Close"
          className="-mt-2 -mr-3"
          onClick={onClose}
        >
          <CloseIcon />
        </Button>
      </div>

      {boundary && stage === "compose" && (
        <div className="bg-wash mt-4 rounded-lg p-4">
          <p className="text-pretty">
            You jumped ahead. Mitro searches only up to {boundary.chapter}, the last part you read.
          </p>
          <button type="button" onClick={boundary.onRead} className="link tap mt-2">
            I have read up to here
          </button>
        </div>
      )}

      {asked && stage !== "compose" && (
        <p lang={languageOf(asked.text)} className="mt-4 font-medium">
          {asked.text}
        </p>
      )}

      {stage === "compose" && pickLanguage && !asked && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <p className="w-full">Translate into</p>
          {/* The language of the answers comes first. */}
          {LANGUAGES.filter((l) => l.id !== "en")
            .sort((a, b) => +(b.id === me?.answer_language) - +(a.id === me?.answer_language))
            .map((l) => (
              <Button
                key={l.id}
                variant="outline"
                onClick={() => ask({ text: PRESET_TEXT.translate, voice: false }, preset, l.id)}
              >
                <span lang={l.id}>{l.own}</span>
              </Button>
            ))}
        </div>
      )}

      {stage === "compose" && !(pickLanguage && !asked) && (
        <form
          className="mt-5"
          onSubmit={(event) => {
            event.preventDefault();
            submit();
          }}
        >
          {speaking ? (
            <VoiceStage voice={voice} />
          ) : (
            <>
              <Textarea
                ref={field}
                value={text}
                autoFocus={!preset}
                maxLength={600}
                rows={3}
                aria-label="Your question"
                placeholder="Ask in your own language"
                onChange={(event) => setText(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    submit();
                  }
                }}
              />
              <Heard voice={voice} />
              <LanguageChoice
                legend="Answer in"
                legendClassName="text-soft text-small mb-1.5"
                className="mt-4"
                sessionId={sessionId}
              />
              <div className="mt-5 flex gap-3">
                <SpeakButton voice={voice} />
                <Button type="submit" className="flex-1" disabled={!me}>
                  Ask
                </Button>
              </div>
            </>
          )}
        </form>
      )}

      <div aria-live="polite">
        {stage === "asking" && (
          <div className="mt-5">
            <p className="text-voice">Reading your pages…</p>
            <Waterline className="mt-3" line={{ mode: "thinking" }} />
          </div>
        )}
        <VoiceProblem message={problem} voice={voice} />
        {failed && (
          <Button
            variant="outline"
            className="mt-2"
            onClick={() => ask(failed.question, failed.use, failed.into)}
          >
            Try again
          </Button>
        )}
        {stage === "answered" && answer && (
          <div className="mt-3">
            <AnswerView
              autoPlay={asked?.voice}
              onCitation={onCitation}
              shown={{
                id: answer.explanation_event_id,
                status: answer.status,
                kind: answer.kind,
                answer: answer.answer,
                language: answer.answer_language,
                citations: answer.citations,
                memories: answer.memories,
              }}
            />
            <div className="mt-5 flex flex-wrap items-center justify-between gap-2">
              <Button
                variant="quiet"
                onClick={() => {
                  setText("");
                  voice.forget();
                  setAnswer(null);
                  onAnswer(null);
                  setAsked({ text: "", voice: false });
                  setStage("compose");
                }}
              >
                Ask another question
              </Button>
              <p className="text-soft text-small">Written by AI. It can be wrong.</p>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
