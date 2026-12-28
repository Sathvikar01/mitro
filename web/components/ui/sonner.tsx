"use client";

import { Toaster as Sonner } from "sonner";

const PIECES = {
  toast:
    "bg-teal text-on-teal flex w-(--width) items-center gap-3 rounded-lg px-5 py-3.5 text-base shadow-(--lift)",
  error: "bg-brick! text-on-brick!",
  actionButton: "ml-auto min-h-11 shrink-0 px-2 font-medium underline underline-offset-4",
};

/** Short news about what the reader did. It stands at the top, away from the thumb. */
export function Toaster() {
  return (
    <Sonner
      position="top-center"
      closeButton
      duration={6000}
      icons={{ success: null, error: null }}
      toastOptions={{ unstyled: true, classNames: PIECES }}
    />
  );
}
