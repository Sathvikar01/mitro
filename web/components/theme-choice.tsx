"use client";

import { useTheme } from "next-themes";
import type { CSSProperties, MouseEvent } from "react";
import { flushSync } from "react-dom";

const LIGHTS = [
  { id: "light", name: "Light", paper: "#ffffff", ink: "#192b2a" },
  { id: "sepia", name: "Sepia", paper: "#f3e9d6", ink: "#33291c" },
  { id: "dark", name: "Dark", paper: "#162625", ink: "#e3eae6" },
];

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

export function ThemeChoice({ name = "theme" }: { name?: string }) {
  const { theme, change } = useLight();
  return (
    <fieldset>
      <legend className="mb-2 font-medium">Page colour</legend>
      <div className="grid grid-cols-3 gap-2">
        {LIGHTS.map((light) => (
          <label
            key={light.id}
            style={{ "--p": light.paper, "--k": light.ink } as CSSProperties}
            className="has-checked:ring-voice has-focus-visible:outline-voice relative flex h-14 cursor-pointer items-center justify-center rounded-lg bg-(--p) font-medium text-(--k) ring-1 ring-[#7d8f8c] transition-transform duration-300 ease-out active:scale-95 has-checked:ring-3 has-focus-visible:outline-2 has-focus-visible:outline-offset-5"
          >
            <input
              type="radio"
              name={name}
              className="absolute inset-0 cursor-pointer opacity-0"
              checked={theme === light.id}
              onChange={() => undefined}
              onClick={(event) => change(light.id, event)}
            />
            {light.name}
          </label>
        ))}
      </div>
      <label className="mt-2 flex min-h-11 cursor-pointer items-center gap-2.5">
        <input
          type="radio"
          name={name}
          className="accent-voice size-4.5"
          checked={theme === "system"}
          onChange={() => undefined}
          onClick={(event) => change("system", event)}
        />
        Same as this device
      </label>
    </fieldset>
  );
}
