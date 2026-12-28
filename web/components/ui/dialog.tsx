"use client";

import { Dialog as Primitive } from "@base-ui/react/dialog";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

const Dialog = Primitive.Root;
const DialogClose = Primitive.Close;

const SCRIM =
  "fixed inset-0 z-50 bg-[#0c2425]/45 transition-opacity duration-300 data-ending-style:opacity-0 data-starting-style:opacity-0";

function DialogContent({ className, children, ...props }: Primitive.Popup.Props) {
  return (
    <Primitive.Portal>
      <Primitive.Backdrop className={SCRIM} />
      <Primitive.Popup
        className={cn(
          "bg-leaf text-ink fixed top-1/2 left-1/2 z-50 grid max-h-[calc(100dvh-2rem)] w-[min(30rem,calc(100vw-2rem))] -translate-x-1/2 -translate-y-1/2 gap-6 overflow-y-auto rounded-xl p-6 shadow-(--lift) outline-none sm:p-8",
          "transition-[opacity,translate] duration-300 ease-out data-ending-style:opacity-0 data-starting-style:translate-y-[calc(-50%+1.5rem)] data-starting-style:opacity-0",
          className,
        )}
        {...props}
      >
        {children}
      </Primitive.Popup>
    </Primitive.Portal>
  );
}

function DialogHeader({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("space-y-2", className)} {...props} />;
}

function DialogFooter({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      className={cn("flex flex-col-reverse gap-3 sm:flex-row sm:justify-end", className)}
      {...props}
    />
  );
}

function DialogTitle({ className, ...props }: Primitive.Title.Props) {
  return <Primitive.Title className={cn("display text-title", className)} {...props} />;
}

function DialogDescription({ className, ...props }: Primitive.Description.Props) {
  return <Primitive.Description className={cn("text-soft text-pretty", className)} {...props} />;
}

export {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  SCRIM,
};
