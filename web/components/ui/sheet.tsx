"use client";

import { Dialog as Primitive } from "@base-ui/react/dialog";

import { CloseIcon } from "@/components/icons";
import { cn } from "@/lib/utils";

import { Button } from "./button";
import { SCRIM } from "./dialog";

const Sheet = Primitive.Root;

const SIDES = {
  left: "inset-y-0 left-0 w-[min(25rem,90vw)] data-ending-style:-translate-x-full data-starting-style:-translate-x-full",
  right:
    "inset-y-0 right-0 w-[min(27rem,90vw)] data-ending-style:translate-x-full data-starting-style:translate-x-full",
  bottom:
    "inset-x-0 bottom-0 max-h-[88dvh] rounded-t-xl pb-[env(safe-area-inset-bottom)] data-ending-style:translate-y-full data-starting-style:translate-y-full",
};

function SheetContent({
  side,
  showCloseButton = true,
  className,
  children,
  ...props
}: Primitive.Popup.Props & { side: keyof typeof SIDES; showCloseButton?: boolean }) {
  return (
    <Primitive.Portal>
      <Primitive.Backdrop className={SCRIM} />
      <Primitive.Popup
        className={cn(
          "bg-leaf text-ink fixed z-50 flex flex-col overflow-y-auto overscroll-contain shadow-(--lift) transition-[translate] duration-500 ease-out outline-none data-ending-style:duration-250",
          SIDES[side],
          className,
        )}
        {...props}
      >
        {children}
        {showCloseButton && (
          <Primitive.Close
            render={
              <Button
                variant="ghost"
                size="icon"
                aria-label="Close"
                className="absolute top-3 right-3"
              />
            }
          >
            <CloseIcon />
          </Primitive.Close>
        )}
      </Primitive.Popup>
    </Primitive.Portal>
  );
}

function SheetTitle({ className, ...props }: Primitive.Title.Props) {
  return <Primitive.Title className={cn("display text-title", className)} {...props} />;
}

function SheetDescription({ className, ...props }: Primitive.Description.Props) {
  return <Primitive.Description className={cn("text-soft", className)} {...props} />;
}

export { Sheet, SheetContent, SheetDescription, SheetTitle };
