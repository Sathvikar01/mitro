"use client";

import { LoaderCircle, Mic, Square, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import useSWR from "swr";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { messageOf, send } from "@/lib/api";
import { LANGUAGES } from "@/lib/languages";
import type { Answer, Citation, Language, PickedText, Profile, Transcript } from "@/lib/types";
import { MAX_SECONDS, type Recording, useRecorder } from "@/lib/use-recorder";

import { AnswerView } from "./answer-view";

export type Preset = "explain" | "translate";

type Props = {
  bookId: string;
  sessionId: string | null;
  picked: PickedText | null;
  preset: Preset | null;
  /** Set when the reader jumped past the part they read. */
  boundary: { chapter: string; onRead: () => void } | null;
  onAnswered: () => void;
  onCitation: (citation: Citation) => void;
  onClose: () => void;
};

const PRESET_TEXT: Record<Preset, string> = {
  explain: "Explain this passage.",
  translate: "Translate this passage.",
};

type Asked = { text: string; voice: boolean };

/** One question about the book, by voice or typing, and its answer. It is not a chat. */
export function Companion(props: Props) {
  const { bookId, sessionId, picked, preset, boundary, onAnswered, onCitation, onClose } = props;
  const { data: me, mutate: mutateMe } = useSWR<Profile>("/me");
  const language = me?.answer_language ?? "en";
  const [text, setText] = useState("");
  const [heard, setHeard] = useState<Transcript | null>(null);
  const [stage, setStage] = useState<"compose" | "listening" | "asking" | "answered">("compose");
  const [asked, setAsked] = useState<Asked | null>(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const pickLanguage = preset === "translate" && language === "en";

  async function ask(question: Asked, use: Preset | null, into: Language) {
    setProblem(null);
    setAsked(question);
    setStage("asking");
    try {
      const reply = await send<Answer>("POST", `/books/${bookId}/questions`, {
        body: {
          question: question.text,
          answer_language: into,
          input_mode: question.voice ? "voice" : "text",
          selections: picked?.selections ?? [],
          preset: use,
          transcript_event_id: question.voice ? heard?.transcript_event_id : null,
          session_id: sessionId,
          idempotency_key: crypto.randomUUID(),
        },
      });
      setAnswer(reply);
      setStage("answered");
      onAnswered();
    } catch (error) {
      setProblem(messageOf(error));
      setStage("compose");
    }
  }

  const transcribe = useCallback(
    async ({ audio, seconds }: Recording) => {
      setStage("listening");
      const form = new FormData();
      form.append("audio", audio, "question");
      form.append("seconds", seconds.toFixed(2));
      form.append("idempotency_key", crypto.randomUUID());
      if (sessionId) form.append("session_id", sessionId);
      try {
        const result = await send<Transcript>("POST", `/books/${bookId}/transcriptions`, { form });
        setHeard(result);
        setText(result.transcript);
      } catch (error) {
        setProblem(messageOf(error));
      }
      setStage("compose");
      requestAnimationFrame(() => field.current?.focus());
    },
    [bookId, sessionId],
  );
  const recorder = useRecorder(transcribe);
  const recording = recorder.state === "recording";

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

  async function chooseLanguage(next: Language) {
    if (!me || next === language) return;
    await mutateMe({ ...me, answer_language: next }, { revalidate: false });
    await send("POST", "/statements", {
      body: {
        statement: { event_type: "PREFERENCE_STATED", preference: "answer_language", value: next },
        session_id: sessionId,
        idempotency_key: crypto.randomUUID(),
      },
    }).catch(() => undefined); // The choice still applies here. The next one is saved again.
  }

  const submit = () => {
    const question = text.trim();
    recorder.stop();
    if (question.length < 2) {
      setProblem("Type a question first.");
      return;
    }
    void ask({ text: question, voice: heard !== null }, null, language);
  };

  return (
    <section aria-label="Ask Serene" className="bg-page rounded-lg p-5">
      <div className="flex items-start gap-3">
        {picked ? (
          <blockquote className="font-book line-clamp-3 flex-1 text-[1.0625rem]">
            <span className="mark cursor-auto" data-pending="true">
              {picked.quote}
            </span>
          </blockquote>
        ) : (
          <h2 className="font-book flex-1 text-xl">Ask about what you have read</h2>
        )}
        <Button
          variant="ghost"
          size="icon"
          aria-label="Close"
          className="-mt-1 -mr-2"
          onClick={onClose}
        >
          <X />
        </Button>
      </div>

      {boundary && stage === "compose" && (
        <div className="bg-haldi-soft mt-4 rounded-md p-3 text-[0.9375rem]">
          <p className="text-pretty">
            You jumped ahead. Answers stop at {boundary.chapter}, the last part you read.
          </p>
          <button
            type="button"
            onClick={boundary.onRead}
            className="mt-1 underline underline-offset-4"
          >
            I have read up to here
          </button>
        </div>
      )}

      {asked && stage !== "compose" && stage !== "listening" && (
        <p className="mt-4 font-medium">{asked.text}</p>
      )}

      {stage === "compose" && pickLanguage && !asked && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <p className="w-full">Translate into</p>
          {LANGUAGES.filter((l) => l.id !== "en").map((l) => (
            <Button
              key={l.id}
              variant="outline"
              size="lg"
              className="h-11 px-5 text-base"
              onClick={() => ask({ text: PRESET_TEXT.translate, voice: false }, preset, l.id)}
            >
              <span lang={l.id}>{l.own}</span>
            </Button>
          ))}
        </div>
      )}

      {(stage === "compose" || stage === "listening") && !(pickLanguage && !asked) && (
        <form
          className="mt-4"
          onSubmit={(event) => {
            event.preventDefault();
            submit();
          }}
        >
          <Textarea
            ref={field}
            value={text}
            autoFocus={!preset}
            maxLength={600}
            rows={3}
            aria-label="Your question"
            placeholder={recording ? "Listening…" : "Ask in Kannada, Hindi or English"}
            disabled={recording || stage === "listening"}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                submit();
              }
            }}
            className="min-h-20 text-base md:text-base"
          />
          {heard && !recording && stage === "compose" && (
            <p className="text-ink-soft mt-2 text-[0.9375rem]">
              This is what Serene heard. Correct it if a word is wrong.
            </p>
          )}
          <fieldset className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1">
            <legend className="text-ink-soft float-left mr-3 text-[0.9375rem]">Answer in</legend>
            {LANGUAGES.map((l) => (
              <label key={l.id} className="flex cursor-pointer items-center gap-1.5 py-1">
                <input
                  type="radio"
                  name="answer-language"
                  className="accent-peacock size-4"
                  checked={Boolean(me) && language === l.id}
                  disabled={!me}
                  onChange={() => chooseLanguage(l.id)}
                />
                <span lang={l.id}>{l.own}</span>
              </label>
            ))}
          </fieldset>
          <div className="mt-4 flex gap-2">
            {recording ? (
              <Button
                type="button"
                variant="destructive"
                className="h-11 flex-1 text-base tabular-nums"
                onClick={recorder.stop}
              >
                <Square />
                Stop, {MAX_SECONDS - recorder.seconds} s left
              </Button>
            ) : (
              <Button
                type="button"
                variant="secondary"
                className="h-11 flex-1 text-base"
                disabled={recorder.state === "starting" || stage === "listening"}
                onClick={() => {
                  setProblem(null);
                  void recorder.start();
                }}
              >
                {stage === "listening" ? <LoaderCircle className="animate-spin" /> : <Mic />}
                {stage === "listening" ? "Writing it down…" : heard ? "Speak again" : "Speak"}
              </Button>
            )}
            <Button
              type="submit"
              className="h-11 flex-1 text-base"
              disabled={recording || stage === "listening" || !me}
            >
              Ask
            </Button>
          </div>
        </form>
      )}

      <div aria-live="polite">
        {stage === "asking" && (
          <p className="text-peacock mt-4 flex items-center gap-2">
            <LoaderCircle className="size-4 animate-spin" aria-hidden />
            Reading your pages…
          </p>
        )}
        {(problem ?? recorder.problem) && (
          <p role="alert" className="text-madder mt-3">
            {problem ?? recorder.problem}
          </p>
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
                variant="secondary"
                size="lg"
                onClick={() => {
                  setText("");
                  setHeard(null);
                  setAnswer(null);
                  setAsked({ text: "", voice: false });
                  setStage("compose");
                }}
              >
                Ask another question
              </Button>
              <p className="text-ink-soft text-[0.9375rem]">Written by AI. It can be wrong.</p>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
