import { cn } from "@/lib/utils";

import { Select } from "./select";

/** One value out of a list, in the form that each device has for it. */
export function Choice({
  id,
  label,
  value,
  options,
  onChange,
  className,
}: {
  id?: string;
  label?: string;
  value: string;
  options: string[][];
  onChange: (value: string) => void;
  className?: string;
}) {
  return (
    <Select
      id={id}
      aria-label={label}
      className={cn("w-auto max-w-full sm:max-w-[20rem]", className)}
      value={value}
      onChange={(event) => onChange(event.target.value)}
    >
      {options.map(([key, name]) => (
        <option key={key} value={key}>
          {name}
        </option>
      ))}
    </Select>
  );
}
