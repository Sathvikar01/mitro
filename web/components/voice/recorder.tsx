"use client";

import { type RefObject, useCallback, useEffect, useRef, useState } from "react";

import { CheckIcon, MicIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { messageOf } from "@/lib/api";
import { LANGUAGES } from "@/lib/languages";
import { clock } from "@/lib/today";
import { transcribe } from "@/lib/transcribe";
import type { Transcript } from "@/lib/types";
import { MAX_SECONDS, type Recording, useRecorder } from "@/lib/use-recorder";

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

export function SpeakButton({ voice, disabled }: { voice: Voice; disabled?: boolean }) {
  return (
    <Button
      type="button"
      variant="outline"
      className="flex-1 sm:flex-none"
      disabled={disabled || voice.state === "starting"}
      onClick={voice.start}
    >
      <MicIcon />
      {voice.heard ? "Speak again" : "Speak"}
    </Button>
  );
}

/** It takes the place of the text field while Mitro listens, and while it writes the words down. */
export function VoiceStage({ voice }: { voice: Voice }) {
  const left = MAX_SECONDS - voice.seconds;
  return (
    <div className="bg-wash rounded-xl p-5" data-voice={voice.writing ? "writing" : "listening"}>
      <div className="flex items-baseline justify-between gap-4">
        <p role="status" className="font-medium">
          {voice.writing ? "Writing down what you said…" : "Mitro listens"}
        </p>
        {voice.recording && (
          <p className="text-soft text-small tabular-nums">
            {clock(voice.seconds)}
            {left <= 8 && `, ${left} s left`}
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
            Done
          </Button>
          <Button type="button" variant="ghost" onClick={voice.cancel}>
            Cancel
          </Button>
        </div>
      )}
    </div>
  );
}

/** What Mitro heard, and in which language. A wrong word is corrected before it is used. */
export function Heard({ voice }: { voice: Voice }) {
  const language = LANGUAGES.find((l) => l.id === voice.heard?.detected_language);
  if (!voice.heard) return null;
  return (
    <p className="text-soft text-small mt-2">
      This is what Mitro heard{language && <> in {language.name}</>}. Correct it if a word is wrong.
    </p>
  );
}

export function VoiceProblem({ message, voice }: { message: string | null; voice: Voice }) {
  const shown = message ?? voice.problem;
  if (!shown) return null;
  return (
    <div role="alert" className="text-brick mt-3">
      <p>{shown}</p>
      {!message && voice.retry && (
        <Button type="button" variant="outline" className="mt-2" onClick={voice.retry}>
          Try the same recording again
        </Button>
      )}
    </div>
  );
}
