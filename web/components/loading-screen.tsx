"use client";

import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { Logo } from "@/components/brand";

type Opening = { open: boolean; hold: () => () => void };

const Context = createContext<Opening>({ open: true, hold: () => () => undefined });

/** Keeps the loading screen while this part waits. True: the page is not shown yet. */
export function useHoldsScreen(): boolean {
  const { open, hold } = useContext(Context);
  useLayoutEffect(() => (open ? undefined : hold()), [open, hold]);
  return !open;
}

/**
 * The page comes as a whole. Until `ready`, and while a `Loading` in it waits, the screen covers it.
 * It opens once: what loads later has its own form in the page. A page that has all its data at its
 * first moment never shows the screen.
 */
export function LoadingScreen({ ready, children }: { ready: boolean; children: ReactNode }) {
  const [stage, setStage] = useState<"waits" | "leaves" | "gone">("waits");
  const [releases, setReleases] = useState(0);
  const holds = useRef(0);
  const painted = useRef(false);

  // The effects of the parts run before this one, so their holds are counted already.
  useLayoutEffect(() => {
    if (stage === "waits" && ready && holds.current === 0)
      setStage(painted.current ? "leaves" : "gone");
    painted.current = true;
  }, [stage, ready, releases]);

  const hold = useCallback(() => {
    holds.current += 1;
    return () => {
      holds.current -= 1;
      setReleases((count) => count + 1);
    };
  }, []);
  const open = stage !== "waits";
  const opening = useMemo(() => ({ open, hold }), [open, hold]);

  return (
    <Context value={opening}>
      {children}
      {stage !== "gone" && (
        <div
          role="status"
          className="loading-screen bg-paper text-ink fixed inset-0 z-50 grid place-items-center"
          data-open={open}
          onAnimationEnd={(event) => {
            if (open && event.target === event.currentTarget) setStage("gone");
          }}
        >
          <div className="flex flex-col items-center gap-5">
            <Logo className="h-20" />
            <span aria-hidden className="display text-title">
              Mitro
            </span>
            <span aria-hidden className="loading-line bg-rule h-1 w-32 rounded-full" />
            {!open && <span className="sr-only">Opening Mitro…</span>}
          </div>
        </div>
      )}
    </Context>
  );
}
