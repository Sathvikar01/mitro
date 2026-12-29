"use client";

import { Menu as Primitive } from "@base-ui/react/menu";
import type { ReactNode } from "react";

import { MoreIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** The actions of one thing, behind one button. `label` names the thing for a screen reader. */
export function ActionMenu({
  label,
  className,
  children,
}: {
  label: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <Primitive.Root>
      <Primitive.Trigger
        render={
          <Button
            variant="ghost"
            size="icon"
            aria-label={label}
            title={label}
            className={cn("text-soft", className)}
          />
        }
      >
        <MoreIcon />
      </Primitive.Trigger>
      <Primitive.Portal>
        <Primitive.Positioner align="end" sideOffset={4} collisionPadding={12} className="z-50">
          <Primitive.Popup className="bg-leaf text-ink border-rule min-w-44 origin-(--transform-origin) rounded-lg border p-1 shadow-(--lift) transition-[opacity,scale] duration-150 ease-out outline-none data-ending-style:opacity-0 data-starting-style:scale-95 data-starting-style:opacity-0">
            {children}
          </Primitive.Popup>
        </Primitive.Positioner>
      </Primitive.Portal>
    </Primitive.Root>
  );
}

export function ActionItem({
  danger = false,
  className,
  ...props
}: Primitive.Item.Props & { danger?: boolean }) {
  return (
    <Primitive.Item
      className={cn(
        "data-highlighted:bg-wash flex min-h-11 cursor-pointer items-center gap-3 rounded-md px-3 outline-none data-disabled:opacity-50",
        danger && "text-brick",
        className,
      )}
      {...props}
    />
  );
}
