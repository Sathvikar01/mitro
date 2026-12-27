import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

import { FIELD } from "./input";

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return (
    <textarea
      className={cn(FIELD, "field-sizing-content min-h-24 resize-none px-3.5 py-3", className)}
      {...props}
    />
  );
}
