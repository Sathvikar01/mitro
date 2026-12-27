"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export const MAX_SECONDS = 28; // Saaras accepts up to 30 seconds in one request.

const TYPES = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"];

export type Recording = { audio: Blob; seconds: number };

type Sound = { context: AudioContext; analyser: AnalyserNode };

/** Only for the picture of the voice. Without it, the recording is the same. */
function listenTo(stream: MediaStream): Sound | null {
  try {
    const context = new AudioContext();
    const analyser = context.createAnalyser();
    analyser.fftSize = 512;
    context.createMediaStreamSource(stream).connect(analyser);
    return { context, analyser };
  } catch {
    return null;
  }
}

export function useRecorder(onDone: (recording: Recording) => void) {
  const [state, setState] = useState<"idle" | "starting" | "recording">("idle");
  const [seconds, setSeconds] = useState(0);
  const [problem, setProblem] = useState<string | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const turn = useRef(0); // A recording of an earlier turn was cancelled.
  const sound = useRef<Sound | null>(null);
  const done = useRef(onDone);
  useEffect(() => {
    done.current = onDone;
  });

  const start = useCallback(async () => {
    setProblem(null);
    if (!navigator.mediaDevices || typeof MediaRecorder === "undefined") {
      setProblem("This browser cannot record sound. Type your question.");
      return;
    }
    setState("starting");
    const mine = ++turn.current;
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (error) {
      if (mine !== turn.current) return;
      const refused = error instanceof DOMException && error.name === "NotAllowedError";
      setProblem(
        refused
          ? "The microphone is blocked. Allow it in the browser settings, or type your question."
          : "No microphone was found. Type your question.",
      );
      setState("idle");
      return;
    }
    if (mine !== turn.current) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    const mimeType = TYPES.find((type) => MediaRecorder.isTypeSupported(type));
    const active = new MediaRecorder(stream, { mimeType, audioBitsPerSecond: 48_000 });
    const parts: Blob[] = [];
    const heard = (sound.current = listenTo(stream));
    const began = performance.now();
    const clock = setInterval(() => {
      const passed = (performance.now() - began) / 1000;
      setSeconds(Math.floor(passed));
      if (passed >= MAX_SECONDS && active.state === "recording") active.stop();
    }, 250);
    active.ondataavailable = (event) => parts.push(event.data);
    active.onstop = () => {
      clearInterval(clock);
      stream.getTracks().forEach((track) => track.stop());
      void heard?.context.close();
      if (mine !== turn.current) return;
      recorder.current = null;
      setState("idle");
      done.current({
        audio: new Blob(parts, { type: active.mimeType.split(";")[0] }),
        seconds: Math.min(30, Math.max(0.1, (performance.now() - began) / 1000)),
      });
    };
    recorder.current = active;
    setSeconds(0);
    setState("recording");
    active.start();
  }, []);

  const stop = useCallback(() => recorder.current?.stop(), []);

  /** Stops and forgets the recording. Nothing is sent. */
  const cancel = useCallback(() => {
    turn.current += 1;
    recorder.current?.stop();
    recorder.current = null;
    setState("idle");
  }, []);

  const clear = useCallback(() => setProblem(null), []);

  /** How loud it is now, from 0 to 1. */
  const level = useCallback(() => {
    if (!sound.current) return 0;
    const wave = new Uint8Array(sound.current.analyser.fftSize);
    sound.current.analyser.getByteTimeDomainData(wave);
    const power = wave.reduce((sum, value) => sum + ((value - 128) / 128) ** 2, 0) / wave.length;
    return Math.min(1, Math.sqrt(power) * 4.5);
  }, []);

  useEffect(
    () => () => {
      turn.current += 1;
      recorder.current?.stop();
    },
    [],
  );

  return { state, seconds, problem, start, stop, cancel, clear, level };
}
