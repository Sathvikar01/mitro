"use client";

import { Pause, Play } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";

export function SampleAudio() {
  const audio = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  return (
    <>
      <audio
        ref={audio}
        src="/kannada-answer.mp3"
        preload="none"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
      />
      <Button
        variant="outline"
        size="lg"
        onClick={() => (playing ? audio.current?.pause() : audio.current?.play())}
      >
        {playing ? <Pause /> : <Play />}
        {playing ? "Pause" : "Listen in Kannada"}
      </Button>
    </>
  );
}
