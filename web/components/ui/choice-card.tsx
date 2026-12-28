import type { ComponentProps } from "react";

/** One choice of a group, with a line that says what it means. The whole card can be pressed. */
export function ChoiceCard({
  title,
  what,
  type = "radio",
  ...props
}: Omit<ComponentProps<"input">, "className"> & { title: string; what?: string }) {
  return (
    <label className="border-rule has-checked:border-voice has-checked:bg-wash has-focus-visible:outline-ring flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border px-4 py-2 transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2">
      <input type={type} className="accent-voice size-4 shrink-0" {...props} />
      <span className="min-w-0">
        <span className="block break-words">{title}</span>
        {what && <span className="text-soft text-small block">{what}</span>}
      </span>
    </label>
  );
}
