"use client";

import { useSyncExternalStore } from "react";

const listeners = new Set<() => void>();

function subscribe(notify: () => void) {
  listeners.add(notify);
  window.addEventListener("storage", notify);
  return () => {
    listeners.delete(notify);
    window.removeEventListener("storage", notify);
  };
}

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

/** A display setting that belongs to this device, for example the text size. */
export function useStored(key: string, initial: number): [number, (value: number) => void] {
  const raw = useSyncExternalStore(
    subscribe,
    () => read(key),
    () => null,
  );
  const value = raw === null || !Number.isFinite(Number(raw)) ? initial : Number(raw);
  return [
    value,
    (next) => {
      try {
        localStorage.setItem(key, String(next));
      } catch {
        return;
      }
      listeners.forEach((notify) => notify());
    },
  ];
}

export function useMedia(query: string): boolean {
  return useSyncExternalStore(
    (notify) => {
      const media = window.matchMedia(query);
      media.addEventListener("change", notify);
      return () => media.removeEventListener("change", notify);
    },
    () => window.matchMedia(query).matches,
    () => false,
  );
}
