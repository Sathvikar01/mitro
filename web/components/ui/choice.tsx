import { FIELD } from "@/components/ui/input";
import { cn } from "@/lib/utils";

/** One value out of a list, in the form that each device has for it. */
export function Choice({
  id,
  label,
  value,
  options,
  onChange,
}: {
  id?: string;
  label?: string;
  value: string;
  options: string[][];
  onChange: (value: string) => void;
}) {
  return (
    <select
      id={id}
      aria-label={label}
      className={cn(FIELD, "h-11 w-auto max-w-full px-3 sm:max-w-[20rem]")}
      value={value}
      onChange={(event) => onChange(event.target.value)}
    >
      {options.map(([key, name]) => (
        <option key={key} value={key}>
          {name}
        </option>
      ))}
    </select>
  );
}
