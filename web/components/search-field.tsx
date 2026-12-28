import type { Ref } from "react";

import { Input } from "@/components/ui/input";

export function SearchField({
  label,
  value,
  onChange,
  ref,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  ref?: Ref<HTMLInputElement>;
}) {
  return (
    <div className="relative min-w-0 md:w-72">
      <svg
        aria-hidden
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.7}
        strokeLinecap="round"
        className="text-soft pointer-events-none absolute top-3 left-3.5 size-5"
      >
        <circle cx="10.5" cy="10.5" r="7" />
        <path d="m16 16 5 5" />
      </svg>
      <Input
        ref={ref}
        type="search"
        aria-label={label}
        placeholder={label}
        className="border-rule h-11 pl-11"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </div>
  );
}
