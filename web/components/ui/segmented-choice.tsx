import { type MouseEvent, type ReactNode, useId } from "react";

import { cn } from "@/lib/utils";

/** One of a few. What is chosen looks the same here as in the menu and in the chapters. */
export function SegmentedChoice<Id extends string | number>({
  name,
  legend,
  legendClassName = "mb-2 block font-medium",
  value,
  options,
  onChoose,
  row = false,
  className = "auto-cols-fr grid-flow-col",
}: {
  /** The name of the group for the browser. Two groups on one page need two names. */
  name: string;
  legend: string;
  legendClassName?: string;
  value: Id | undefined;
  options: { id: Id; label: ReactNode }[];
  onChoose: (id: Id, event: MouseEvent) => void;
  /** The legend stands beside the options. */
  row?: boolean;
  className?: string;
}) {
  const label = useId();
  return (
    <div
      role="radiogroup"
      aria-labelledby={label}
      className={row ? "flex items-center gap-3" : undefined}
    >
      <span id={label} className={row ? "w-24 shrink-0" : legendClassName}>
        {legend}
      </span>
      <div className={cn("border-field grid min-w-0 flex-1 gap-1 rounded-xl border p-[3px]", className)}>
        {options.map(({ id, label }) => (
          <label
            key={id}
            className="has-checked:chosen not-has-checked:hover:bg-wash has-focus-visible:outline-ring relative flex h-11 cursor-pointer items-center justify-center gap-2 rounded-[0.5625rem] px-3 transition-colors duration-200 has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
          >
            <input
              type="radio"
              name={name}
              className="absolute inset-0 cursor-pointer opacity-0"
              checked={value === id}
              onChange={() => undefined}
              // A click comes for a press, for a key and for a screen reader, and it has a place.
              onClick={(event) => onChoose(id, event)}
            />
            {label}
          </label>
        ))}
      </div>
    </div>
  );
}
