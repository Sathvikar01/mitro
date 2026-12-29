"use client";

import { useTheme } from "next-themes";
import type { MouseEvent } from "react";
import { flushSync } from "react-dom";

import { SegmentedChoice } from "@/components/ui/segmented-choice";
import { useWords } from "@/lib/words";
import { SETTINGS } from "@/lib/words/pages";

const LIGHTS = [
  { id: "light", paper: "#ffffff" },
  { id: "sepia", paper: "#efe0c2" },
  { id: "dark", paper: "#162626" },
] as const;

/** The new light spreads over the page from the place that was pressed. */
function useLight() {
  const { theme, setTheme } = useTheme();
  function change(next: string, event: MouseEvent) {
    const root = document.documentElement;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (calm || !document.startViewTransition || next === theme) return setTheme(next);
    // The arrow keys change a radio without a pointer. Then the light starts at the control.
    const box = event.currentTarget.getBoundingClientRect();
    root.style.setProperty("--x", `${event.clientX || box.left + box.width / 2}px`);
    root.style.setProperty("--y", `${event.clientY || box.top + box.height / 2}px`);
    root.dataset.light = "";
    const done = () => delete root.dataset.light;
    document.startViewTransition(() => flushSync(() => setTheme(next))).finished.then(done, done);
  }
  return { theme, change };
}

export function ThemeChoice({ row = false }: { row?: boolean }) {
  const { theme, change } = useLight();
  const { t, lang } = useWords(SETTINGS);
  return (
    <div lang={lang}>
      <SegmentedChoice
        name="theme"
        row={row}
        legend={t.colour}
        value={theme}
        onChoose={change}
        options={LIGHTS.map((light) => ({
          id: light.id,
          label: (
            <>
              <span
                aria-hidden
                className="border-field size-4 shrink-0 rounded-full border max-[24rem]:hidden"
                style={{ background: light.paper }}
              />
              {t[light.id]}
            </>
          ),
        }))}
      />
      <label
        className={`${row ? "ml-27" : ""} mt-1 flex min-h-11 w-fit cursor-pointer items-center gap-2.5`}
      >
        <input
          type="radio"
          name="theme"
          className="accent-voice size-4.5"
          checked={theme === "system"}
          onChange={() => undefined}
          onClick={(event) => change("system", event)}
        />
        {t.device}
      </label>
    </div>
  );
}
