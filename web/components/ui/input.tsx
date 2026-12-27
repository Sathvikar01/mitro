import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

// 16 px or more in a field: a phone zooms the page into a smaller one.
export const FIELD =
  "bg-leaf border-field placeholder:text-soft hover:border-voice focus-visible:border-voice w-full min-w-0 rounded-lg border text-base transition-colors disabled:opacity-60";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input className={cn(FIELD, "h-12 px-3.5", className)} {...props} />;
}
