"use client";

import { Tooltip as Primitive } from "@base-ui/react/tooltip";
import type { ReactElement } from "react";

/** The name of a control that shows only its icon. The control has the name for a screen reader too. */
export function Tooltip({
  name,
  lang,
  off = false,
  children,
}: {
  name: string;
  lang?: string;
  /** The control shows its name itself now. */
  off?: boolean;
  /** The control. */
  children: ReactElement;
}) {
  return (
    <Primitive.Root disabled={off}>
      <Primitive.Trigger delay={400} render={children} />
      <Primitive.Portal>
        <Primitive.Positioner sideOffset={8} collisionPadding={12} className="z-50">
          <Primitive.Popup
            lang={lang}
            className="bg-teal text-on-teal origin-(--transform-origin) rounded-md px-2.5 py-1.5 text-sm shadow-(--lift) transition-[opacity,scale] duration-150 ease-out data-ending-style:opacity-0 data-instant:duration-0 data-starting-style:scale-95 data-starting-style:opacity-0"
          >
            {name}
          </Primitive.Popup>
        </Primitive.Positioner>
      </Primitive.Portal>
    </Primitive.Root>
  );
}
