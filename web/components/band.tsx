import type { CSSProperties, ReactNode } from "react";

import { SiteHeader } from "@/components/site-header";
import { Water } from "@/components/water";
import { COLUMN } from "@/lib/column";

/** The water at the top of a page, with its name. */
export function Band({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="on-water">
      <Water />
      <SiteHeader water />
      <div className={`${COLUMN} pt-8 pb-12 md:pt-14 md:pb-16`}>
        <h1 className="display text-page">
          <span className="line">
            <span>{title}</span>
          </span>
        </h1>
        {children && (
          <p
            className="rise text-lead mt-4 max-w-[52ch] text-pretty"
            style={{ "--i": 2 } as CSSProperties}
          >
            {children}
          </p>
        )}
      </div>
    </div>
  );
}
