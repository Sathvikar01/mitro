"use client";

import { useEffect, useRef } from "react";

import type { WaterMessage } from "@/lib/water.worker";

function colour(name: string): [number, number, number] {
  const hex = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const value = parseInt(hex.slice(1), 16);
  return [(value >> 16) / 255, ((value >> 8) & 255) / 255, (value & 255) / 255];
}

/** Runs the water in the pool until the returned function is called. */
function flow(pool: HTMLElement) {
  const surface = document.createElement("canvas");
  if (!surface.transferControlToOffscreen) return; // The flat colour stays.
  pool.append(surface);
  const worker = new Worker(new URL("../lib/water.worker.ts", import.meta.url), {
    type: "module",
  });
  const tell = (message: WaterMessage) => worker.postMessage(message);
  const canvas = surface.transferControlToOffscreen();
  worker.postMessage({ canvas } satisfies WaterMessage, [canvas]);
  worker.onmessage = () => {
    surface.dataset.ready = "true";
  };

  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  let visible = false;
  let from = { x: 0, y: 0 };
  const move = () =>
    tell({
      moving:
        visible &&
        !calm.matches &&
        !document.hidden &&
        !document.documentElement.hasAttribute("data-still"),
    });
  const paint = () =>
    tell({
      tints: { lo: colour("--water-lo"), mid: colour("--water"), hi: colour("--water-hi") },
    });
  const touch = (event: PointerEvent) => {
    if (calm.matches || Math.hypot(event.clientX - from.x, event.clientY - from.y) < 90) return;
    from = { x: event.clientX, y: event.clientY };
    const box = pool.getBoundingClientRect();
    tell({ drop: [(from.x - box.left) / box.height, (box.bottom - from.y) / box.height] });
  };

  const measure = new ResizeObserver(() => {
    const scale = Math.min(0.6, 900 / pool.clientWidth);
    const side = (length: number) => Math.max(1, Math.round(length * scale));
    tell({ size: [side(pool.clientWidth), side(pool.clientHeight)] });
  });
  const watch = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    move();
  });
  const theme = new MutationObserver(() => {
    paint();
    move();
  });
  const around = pool.parentElement!;
  paint();
  measure.observe(pool);
  watch.observe(pool);
  theme.observe(document.documentElement, { attributeFilter: ["class", "data-still"] });
  around.addEventListener("pointermove", touch, { passive: true });
  around.addEventListener("pointerdown", touch, { passive: true });
  document.addEventListener("visibilitychange", move);
  calm.addEventListener("change", move);
  return () => {
    measure.disconnect();
    watch.disconnect();
    theme.disconnect();
    around.removeEventListener("pointermove", touch);
    around.removeEventListener("pointerdown", touch);
    document.removeEventListener("visibilitychange", move);
    calm.removeEventListener("change", move);
    worker.terminate();
    surface.remove();
  };
}

/**
 * The surface behind the first view of a page. It is decoration: without a graphics chip the flat
 * colour stays, a reader who wants less motion gets one still picture, and it stops out of view or
 * when the reader turns "Moving water" off.
 */
export function Water() {
  const pool = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    let stop: (() => void) | undefined;
    const start = () => {
      stop = flow(pool.current!);
    };
    // The words come first.
    if (document.readyState === "complete") start();
    else window.addEventListener("load", start, { once: true });
    return () => {
      window.removeEventListener("load", start);
      stop?.();
    };
  }, []);
  return <span ref={pool} aria-hidden className="water" />;
}
