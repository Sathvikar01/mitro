"use client";

import { useEffect, useRef } from "react";

export const BARS = 56;

export type Line =
  /** The reader speaks: each bar is a real loudness, and the newest one comes in at the right. */
  | { mode: "listening"; level: () => number }
  /** Mitro works: a slow wave moves along the line. */
  | { mode: "thinking" }
  /** Mitro speaks, or can speak: the form of the real sound, filled up to the place. */
  | { mode: "speaking"; peaks: number[] | null; progress: number };

const FLAT = 0.07;

// A quiet, static waveform before the first play. Real audio peaks replace it on load.
const idleWave = Array.from(
  { length: BARS },
  (_, i) => 0.1 + (0.35 + 0.32 * Math.sin(i * 0.43)) * (0.6 + 0.4 * Math.cos(i * 2.41)),
);

/** One line for the whole conversation. It flows from one state into the next. */
export function Waterline({ line, className = "" }: { line: Line; className?: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const now = useRef(line);
  const wake = useRef(() => {});
  useEffect(() => {
    now.current = line;
    wake.current();
  });

  useEffect(() => {
    const surface = canvas.current!;
    const brush = surface.getContext("2d");
    if (!brush) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const heights = new Array<number>(BARS).fill(FLAT);
    const heard: number[] = [];
    let frame = 0;
    let lastHeard = 0;

    const wanted = (index: number, time: number): number => {
      const state = now.current;
      if (state.mode === "listening") return heard[heard.length - BARS + index] ?? FLAT;
      if (state.mode === "thinking") {
        const wave = calm ? 0.5 : 0.5 + 0.5 * Math.sin(index * 0.32 - time / 330);
        return 0.1 + 0.32 * wave ** 3;
      }
      return state.peaks?.[index] ?? idleWave[index];
    };

    const draw = (time: number) => {
      const state = now.current;
      if (state.mode === "listening") {
        if (time - lastHeard > 70) {
          lastHeard = time;
          heard.push(Math.max(FLAT, state.level()));
          if (heard.length > BARS) heard.shift();
        }
      } else heard.length = 0;

      const ratio = window.devicePixelRatio || 1;
      const width = surface.clientWidth;
      const height = surface.clientHeight;
      if (surface.width !== Math.round(width * ratio)) surface.width = Math.round(width * ratio);
      if (surface.height !== Math.round(height * ratio))
        surface.height = Math.round(height * ratio);
      const style = getComputedStyle(surface);
      const strong = style.color;
      const quiet = style.getPropertyValue("--quiet-bar") || strong;
      brush.setTransform(ratio, 0, 0, ratio, 0, 0);
      brush.clearRect(0, 0, width, height);
      brush.lineCap = "round";
      const step = width / BARS;
      brush.lineWidth = Math.min(3.5, step * 0.52);
      let moves = state.mode !== "speaking" && !(calm && state.mode === "thinking");
      for (let index = 0; index < BARS; index++) {
        const goal = wanted(index, time);
        const gap = goal - heights[index];
        heights[index] += calm ? gap : gap * 0.24;
        if (Math.abs(goal - heights[index]) > 0.004) moves = true;
        const half = Math.max(1, (heights[index] * (height - brush.lineWidth)) / 2);
        const x = (index + 0.5) * step;
        const filled = state.mode !== "speaking" || (index + 0.5) / BARS <= state.progress;
        brush.strokeStyle = filled ? strong : quiet;
        brush.beginPath();
        brush.moveTo(x, height / 2 - half);
        brush.lineTo(x, height / 2 + half);
        brush.stroke();
      }
      frame = moves ? requestAnimationFrame(draw) : 0;
    };
    const run = () => {
      frame ||= requestAnimationFrame(draw);
    };
    wake.current = run;
    const size = new ResizeObserver(run);
    size.observe(surface);
    const light = new MutationObserver(run);
    light.observe(document.documentElement, { attributeFilter: ["class"] });
    run();
    return () => {
      cancelAnimationFrame(frame);
      size.disconnect();
      light.disconnect();
      wake.current = () => {};
    };
  }, []);

  return (
    <canvas ref={canvas} aria-hidden className={`text-voice block h-11 w-full ${className}`} />
  );
}
