"use client";

import { useCallback, useEffect, useState } from "react";

import { CloseIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useStored } from "@/lib/stored";
import { fill, useWords } from "@/lib/words";
import { READER } from "@/lib/words/reader";

const DONE = 1;

/** The welcome sends a new reader here with `?first=1`. The guide ends one time, for this device. */
export function useFirstVisit(asked: boolean) {
  const [stored, store] = useStored("mitro:first-visit", 0);
  // A browser can refuse to store. The guide must go away then too.
  const [over, setOver] = useState(false);
  const guiding = asked && !over && stored !== DONE;
  // Without this, a closed guide would come back with a reload or with a shared address.
  useEffect(() => {
    if (!asked || guiding) return;
    const url = new URL(window.location.href);
    if (!url.searchParams.has("first")) return;
    url.searchParams.delete("first");
    window.history.replaceState(null, "", url.pathname + url.search + url.hash);
  }, [asked, guiding]);
  const end = useCallback(() => {
    if (!asked) return;
    setOver(true);
    store(DONE);
    // `store` is new each time, but it writes to the same place.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asked]);
  return { guiding, end };
}

/** What the reader does next: select words, press Explain, or read the answer. */
export type Step = "select" | "explain" | "answer";

/**
 * It stands in the page above the passage that it talks about, so it covers no words. All steps have
 * one place and one height: the selected line must not move away from its tools.
 */
export function FirstVisit({
  open,
  step,
  onTry,
  onEnd,
}: {
  open: boolean;
  step: Step;
  onTry: () => void;
  onEnd: () => void;
}) {
  const { t, lang } = useWords(READER);
  const explain = fill(t.firstExplain, { explain: t.explain });
  const now = { select: t.firstSelect, explain, answer: t.firstAnswer }[step];
  // A screen reader says a change, and not what is there from the start.
  const [awake, setAwake] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setAwake(true), 1200);
    return () => clearTimeout(timer);
  }, []);
  useEffect(() => {
    if (!open) return;
    const leave = (event: KeyboardEvent) => {
      // The first Escape closes what is open, or lets the selected words go.
      if (event.key !== "Escape" || event.defaultPrevented) return;
      if (!document.querySelector('[role="dialog"]')) onEnd();
    };
    window.addEventListener("keydown", leave);
    return () => window.removeEventListener("keydown", leave);
  }, [open, onEnd]);
  return (
    <div
      lang={lang}
      inert={!open}
      className={`grid font-sans text-base leading-normal transition-[grid-template-rows,opacity] duration-500 ease-out select-none ${open ? "grid-rows-[1fr]" : "grid-rows-[0fr] opacity-0"}`}
    >
      <p role="status" className="sr-only">
        {open && awake && now}
      </p>
      <div className="min-h-0 overflow-hidden">
        <div className="bg-wash border-voice relative mt-2 mb-5 flex items-start gap-2 rounded-lg border py-3 pr-1 pl-4">
          <div className="grid min-w-0 flex-1 *:[grid-area:1/1]">
            <div className={step === "select" ? "" : "invisible"}>
              <span className="block font-medium">{t.firstSelect}</span>
              <Button
                variant="outline"
                className="mt-2 h-auto min-h-11 py-2 whitespace-normal"
                onClick={onTry}
              >
                {t.firstTry}
              </Button>
            </div>
            <span className={`font-medium ${step === "explain" ? "" : "invisible"}`}>
              {explain}
            </span>
            <span className={`font-medium ${step === "answer" ? "" : "invisible"}`}>
              {t.firstAnswer}
            </span>
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="-mt-2"
            aria-label={t.firstClose}
            onClick={onEnd}
          >
            <CloseIcon />
          </Button>
          {/* It points at the passage below. */}
          <span
            aria-hidden
            className="bg-wash border-voice absolute -bottom-[7px] left-6 size-3 rotate-45 border-r border-b"
          />
        </div>
      </div>
    </div>
  );
}
