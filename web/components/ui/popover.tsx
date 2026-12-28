"use client";

import { Popover as Primitive } from "@base-ui/react/popover";

import { cn } from "@/lib/utils";

const Popover = Primitive.Root;
const PopoverTrigger = Primitive.Trigger;
const PopoverTitle = Primitive.Title;

function PopoverContent({ className, ...props }: Primitive.Popup.Props) {
  return (
    <Primitive.Portal>
      {/* On a phone it stands at the bottom: the reader sees the text that it changes. */}
      <Primitive.Positioner
        align="end"
        sideOffset={8}
        collisionPadding={12}
        className="z-50 max-sm:fixed! max-sm:inset-x-0! max-sm:top-auto! max-sm:bottom-0! max-sm:transform-none!"
      >
        <Primitive.Popup
          className={cn(
            "bg-leaf text-ink max-h-(--available-height) origin-(--transform-origin) overflow-y-auto rounded-xl p-5 shadow-(--lift) outline-none max-sm:max-h-[60dvh] max-sm:rounded-b-none max-sm:pb-[max(1.25rem,env(safe-area-inset-bottom))]",
            "transition-[opacity,scale] duration-250 ease-out data-ending-style:opacity-0 data-starting-style:scale-95 data-starting-style:opacity-0",
            className,
          )}
          {...props}
        />
      </Primitive.Positioner>
    </Primitive.Portal>
  );
}

export { Popover, PopoverContent, PopoverTitle, PopoverTrigger };
