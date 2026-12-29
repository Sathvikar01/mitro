import type { ComponentProps } from "react";

import { DownIcon } from "@/components/icons";
import { cn } from "@/lib/utils";

/** More words behind a label. The arrow is our own: each browser draws its own triangle. */
export function Disclosure({
  label,
  className,
  children,
  ...props
}: ComponentProps<"details"> & { label: string }) {
  return (
    <details className={cn("group/more", className)} {...props}>
      <summary className="text-voice flex min-h-11 w-fit cursor-pointer list-none items-center gap-1.5 font-medium underline-offset-4 hover:underline [&::-webkit-details-marker]:hidden">
        {label}
        <DownIcon className="size-4 transition-[rotate] duration-200 group-open/more:rotate-180" />
      </summary>
      {children}
    </details>
  );
}
