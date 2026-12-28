"use client";

import { useEffect, useId, useRef, useState } from "react";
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
import { CompareBooks } from "./compare-books";

export type Preset = "explain" | "translate";

/** How much of the book the answer can use. */
type Reach = {
  /** The passage of the question. */
  seq: number;
  furthest: number;
  /** The chapter of `seq`. */
  here: string;
  /** The chapter that the reader has read up to, or null after the whole book. */
  read: string | null;
  /** The reader wants answers "only up to here" when they go back in this book. */
  only: boolean;
  onOnly: (only: boolean) => void;
  onRead: () => void;
};

type Props = {
  bookId: string;
  sessionId: string | null;
  picked: PickedText | null;
  preset: Preset | null;
  reach: Reach;
  /** The answer in the panel, or null when the reader starts another question. */
  onAnswer: (explanationId: string | null) => void;
  onCitation: (citation: Pick<Citation, "seq">) => void;
  onClose: () => void;
};

const PRESET_TEXT: Record<Preset, string> = {
  explain: "Explain this passage.",
  translate: "Translate this passage.",
};

type Asked = { text: string; voice: boolean };
type Failed = { question: Asked; use: Preset; into: Language };
/** What was asked last. `here` means that the answer used the book only up to that place. */
type Last = { use: Preset | null; into: Language; here: string | null };

/** One question about the book, by voice or typing, and its answer. It is not a chat. */
export function Companion(props: Props) {
  const { bookId, sessionId, picked, preset, reach, onAnswer, onCitation, onClose } = props;
  const { data: me } = useSWR<Profile>("/me");
  const language = me?.answer_language ?? "en";
  const [text, setText] = useState("");
  const [stage, setStage] = useState<"compose" | "asking" | "answered">("compose");
  const [asked, setAsked] = useState<Asked | null>(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  // Explain and Translate have no words in the field, so a second try needs its own button.
  const [failed, setFailed] = useState<Failed | null>(null);
  const [last, setLast] = useState<Last | null>(null);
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

  async function ask(question: Asked, use: Preset | null, into: Language, only = reach.only) {
    const upTo = only && reach.seq < reach.furthest ? reach.seq : null;
    report(null);
    voice.settle();
    setAsked(question);
    setLast({ use, into, here: upTo === null ? null : reach.here });
    setStage("asking");
    const content = {
      question: question.text,
      answer_language: into,
      input_mode: question.voice ? "voice" : "text",
      selections: picked?.selections ?? [],
      preset: use,
      up_to_seq: upTo,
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
      className="bg-leaf border-rule min-[70rem]:rise p-5 sm:p-6 min-[70rem]:rounded-xl min-[70rem]:border min-[70rem]:shadow-(--lift)"
    >
      <div className="flex items-start gap-3">
        {picked ? (
          <blockquote
            lang="en"
            className={`font-book flex-1 ${stage === "answered" ? "line-clamp-2" : "line-clamp-3"}`}
          >
            <span className="mark" data-pending="true">
              {picked.quote}
            </span>
          </blockquote>
        ) : (
          <div className="flex-1">
            <h2 className="display text-title">Ask Mitro</h2>
            {reach.seq <= reach.furthest && stage === "compose" && (
              <p className="text-soft mt-1 text-sm">Mitro searches only the pages you’ve read.</p>
            )}
          </div>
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

      {reach.seq > reach.furthest && !picked && stage === "compose" && (
        <div className="bg-wash mt-4 rounded-lg p-4">
          <p className="text-pretty">
            You jumped ahead. Mitro searches only up to {reach.read}, the last part you read.
          </p>
          <Button variant="outline" className="mt-3" onClick={reach.onRead}>
            I have read up to here
          </Button>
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
                autoFocus={!preset || !!asked}
                maxLength={600}
                rows={3}
                aria-label="Your question"
                placeholder={picked ? "What does this passage mean?" : "What’s happened so far?"}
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
              <ReachChoice reach={reach} marked={picked !== null} />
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
      {/* Outside of the form: its own question must not ask this one. */}
      {stage === "compose" && !preset && !speaking && (
        <CompareBooks
          bookId={bookId}
          upTo={reach.only && reach.seq < reach.furthest ? reach.seq : null}
          question={text}
          onPlace={(seq) => onCitation({ seq })}
        />
      )}

      <div aria-live="polite">
        {stage === "asking" && (
          <div className="mt-5">
            <p className="text-voice">
              {last?.here ? "Reading your pages, only up to here…" : "Reading your pages…"}
            </p>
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
            {last?.here && asked && (
              <p className="text-soft text-small mt-4 text-pretty">
                Mitro used the book only up to your place in {last.here}.{" "}
                <button
                  type="button"
                  className="link tap"
                  onClick={() => ask(asked, last.use, last.into, false)}
                >
                  Ask with all you have read
                </button>
              </p>
            )}
            <div className="mt-5 flex flex-wrap items-center justify-between gap-2">
              <Button
                variant="outline"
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

/** The limit of the next answer. A reader who went back can keep the later pages out of it. */
function ReachChoice({ reach, marked }: { reach: Reach; marked: boolean }) {
  const name = useId();
  const { seq, furthest, here, read, only, onOnly } = reach;
  if (seq > furthest && !marked) return null; // The notice about the jump says it.
  if (seq >= furthest) {
    return (
      <p className="text-soft text-small mt-4 text-pretty">
        {read
          ? `Mitro uses the book up to your place in ${read}.`
          : "Mitro uses the whole book. You have read it."}
      </p>
    );
  }
  const options = [
    { only: false, title: "All I have read", what: read ? `Up to ${read}` : "The whole book" },
    {
      only: true,
      title: marked ? "Only up to these words" : "Only up to here",
      what: `Your place in ${here}`,
    },
  ];
  return (
    <fieldset className="mt-4">
      <legend className="text-soft text-small mb-1.5">Answer from</legend>
      <div className="grid gap-2">
        {options.map((option) => (
          <label
            key={option.title}
            className="border-rule has-checked:border-voice has-checked:bg-wash has-focus-visible:outline-ring flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border px-4 py-2 transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
          >
            <input
              type="radio"
              name={name}
              className="accent-voice size-4 shrink-0"
              checked={only === option.only}
              onChange={() => onOnly(option.only)}
            />
            <span className="min-w-0">
              <span className="block">{option.title}</span>
              <span className="text-soft text-small block truncate">{option.what}</span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
