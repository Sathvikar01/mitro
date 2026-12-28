import type { ReactNode } from "react";

import { COLUMN } from "@/lib/column";

/** The name of a page. What the page holds stands in the margin beside it. */
export function PageHead({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className={`${COLUMN} pt-6 md:pt-9`}>
      <div className="space-y-2">
        <h1 className="display text-page">{title}</h1>
        {children && <p className="text-soft max-w-[65ch] text-pretty">{children}</p>}
      </div>
    </div>
  );
}
