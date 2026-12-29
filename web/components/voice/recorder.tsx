"use client";

import { type RefObject, useCallback, useEffect, useRef, useState } from "react";

import { CheckIcon, MicIcon } from "@/components/icons";
import { AccountLink } from "@/components/reader/account-link";
import { needsAccount } from "@/components/reader/limit";
import { Button } from "@/components/ui/button";
import { messageOf } from "@/lib/api";
import { LANGUAGES } from "@/lib/languages";
import { clock } from "@/lib/today";
import { transcribe } from "@/lib/transcribe";
import type { Transcript } from "@/lib/types";
import { MAX_SECONDS, type Recording, useRecorder } from "@/lib/use-recorder";
import { fill, useWords } from "@/lib/words";
import { READER } from "@/lib/words/reader";

import { Waterline } from "./waterline";

/** The way from the reader's voice to words that they can correct. */
export function useVoice({
  bookId,
  sessionId = null,
  field,
  onWords,
  onStart,
}: {
  bookId: string;
  sessionId?: string | null;
  /** The text field that takes the words, and then the focus. */
  field: RefObject<HTMLTextAreaElement | null>;
  onWords: (words: string) => void;
  /** The reader speaks now, so an old message about the form is out of date. */
  onStart: () => void;
}) {
  const [writing, setWriting] = useState(false);
  const [heard, setHeard] = useState<Transcript | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [limited, setLimited] = useState(false);
  // A recording that was not written down stays here, so that the reader need not speak again.
  const [kept, setKept] = useState<Recording | null>(null);
  const words = useRef(onWords);
  useEffect(() => {
    words.current = onWords;
  });

  const write = useCallback(
    async (recording: Recording) => {
      setWriting(true);
      setProblem(null);
      setKept(null);
      try {
        const result = await transcribe(bookId, recording, sessionId);
        setHeard(result);
        words.current(result.transcript);
      } catch (error) {
        setProblem(messageOf(error));
        setLimited(needsAccount(error));
        setKept(recording);
      }
      setWriting(false);
      requestAnimationFrame(() => field.current?.focus());
    },
    [bookId, sessionId, field],
  );
  const recorder = useRecorder(write);
  const { clear } = recorder;
  /** The voice problem and its recording are out of date. What Mitro heard stays. */
  const settle = useCallback(() => {
    clear();
    setProblem(null);
    setKept(null);
  }, [clear]);
  return {
    ...recorder,
    recording: recorder.state === "recording",
    writing,
    heard,
    problem: problem ?? recorder.problem,
    /** The problem is the limit of a guest. */
    limited: problem !== null && limited,
    start: () => {
      settle();
      onStart();
      void recorder.start();
    },
    retry: kept && (() => void write(kept)),
    settle,
    forget: useCallback(() => {
      setHeard(null);
      settle();
    }, [settle]),
  };
}

export type Voice = ReturnType<typeof useVoice>;

export function SpeakButton({
  voice,
  disabled,
  main = false,
  className,
}: {
  voice: Voice;
  disabled?: boolean;
  /** It is the first way to ask here. */
  main?: boolean;
  className?: string;
}) {
  const { t, lang } = useWords(READER);
  return (
    <Button
      type="button"
      variant={main ? "default" : "outline"}
      lang={lang}
      data-speak
      className={className ?? "flex-1 sm:flex-none"}
      disabled={disabled || voice.state === "starting"}
      onClick={voice.start}
    >
      <MicIcon className={main ? "size-6" : ""} />
      {voice.heard ? t.speakAgain : t.speak}
    </Button>
  );
}

/** It takes the place of the text field while Mitro listens, and while it writes the words down. */
export function VoiceStage({ voice }: { voice: Voice }) {
  const { t, lang } = useWords(READER);
  const left = MAX_SECONDS - voice.seconds;
  return (
    <div
      lang={lang}
      className="bg-wash rounded-xl p-5"
      data-voice={voice.writing ? "writing" : "listening"}
    >
      <div className="flex items-baseline justify-between gap-4">
        <p role="status" className="font-medium">
          {voice.writing ? t.writing : t.listens}
        </p>
        {voice.recording && (
          <p className="text-soft text-small tabular-nums">
            {clock(voice.seconds)}
            {left <= 8 && `, ${fill(t.left, { n: left })}`}
          </p>
        )}
      </div>
      <Waterline
        className="my-4 h-16"
        line={voice.writing ? { mode: "thinking" } : { mode: "listening", level: voice.level }}
      />
      {voice.recording && (
        <div className="flex gap-3">
          <Button type="button" className="flex-1" autoFocus onClick={voice.stop}>
            <CheckIcon />
            {t.done}
          </Button>
          <Button type="button" variant="ghost" onClick={voice.cancel}>
            {t.cancel}
          </Button>
        </div>
      )}
    </div>
  );
}

/** What Mitro heard, and in which language. A wrong word is corrected before it is used. */
export function Heard({ voice }: { voice: Voice }) {
  const { t, lang } = useWords(READER);
  const language = LANGUAGES.find((l) => l.id === voice.heard?.detected_language);
  if (!voice.heard) return null;
  return (
    <p lang={lang} className="text-soft text-small mt-2">
      {/* An English sentence has the English name. Each other language has the name that it uses. */}
      {language
        ? fill(t.heardIn, { language: lang === "en" ? language.name : language.own })
        : t.heard}
    </p>
  );
}

export function VoiceProblem({
  message,
  limited = false,
  voice,
}: {
  message: string | null;
  /** The message is about the limit of a guest. */
  limited?: boolean;
  voice: Voice;
}) {
  const { t, lang } = useWords(READER);
  const shown = message ?? voice.problem;
  if (!shown) return null;
  return (
    <div role="alert" className="text-brick mt-3">
      <p>{shown}</p>
      {(message ? limited : voice.limited) && <AccountLink className="mt-3" />}
      {!message && voice.retry && !voice.limited && (
        <Button
          type="button"
          variant="outline"
          lang={lang}
          className="mt-2 h-auto min-h-11 py-2 whitespace-normal"
          onClick={voice.retry}
        >
          {t.sameRecording}
        </Button>
      )}
    </div>
  );
}
