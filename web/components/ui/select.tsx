import type { ComponentProps } from "react";

import { DownIcon } from "@/components/icons";
import { cn } from "@/lib/utils";

import { FIELD } from "./input";

/** The list of the device itself, with our own arrow at a good distance from the edge. */
export function Select({ className, ...props }: ComponentProps<"select">) {
  return (
    <span className={cn("relative block w-full sm:max-w-xs", className)}>
      <select
        className={cn(FIELD, "h-12 cursor-pointer appearance-none truncate pr-11 pl-3.5")}
        {...props}
      />
      <DownIcon className="text-soft pointer-events-none absolute top-1/2 right-3.5 -translate-y-1/2" />
    </span>
  );
}
