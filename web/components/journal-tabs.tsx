"use client";

import Link from "next/link";
import { useState } from "react";

import { SaveCopy } from "@/app/memory/save-copy";
import { ActionItem, ActionMenu } from "@/components/ui/menu";
import { TAB, TabRow } from "@/components/ui/tab-row";
import { COLUMN } from "@/lib/column";
import { fill, useWords } from "@/lib/words";
import { NAV } from "@/lib/words/nav";
import { JOURNAL, SHARED } from "@/lib/words/pages";

const PARTS = [
  { id: "entries", href: "/memory" },
  { id: "connections", href: "/connections" },
  { id: "style", href: "/memory?show=answers" },
] as const;

/** The top of the journal: your own words, what Mitro found between two books, and your wishes. */
export function JournalHead({ part }: { part: (typeof PARTS)[number]["id"] }) {
  const { t, lang } = useWords(JOURNAL);
  const { t: shared } = useWords(SHARED);
  const { t: nav } = useWords(NAV);
  const [copying, setCopying] = useState(false);
  return (
    <div lang={lang} className={`${COLUMN} pt-6 md:pt-9`}>
      <div className="flex items-start justify-between gap-4">
        <div className="space-y-2">
          <h1 className="display text-page">{nav.journal}</h1>
          <p className="text-soft max-w-[65ch] text-pretty">{t.about}</p>
        </div>
        <ActionMenu label={fill(shared.actions, { name: nav.journal })} className="-mr-2.5">
          <ActionItem onClick={() => setCopying(true)}>{t.copy}</ActionItem>
        </ActionMenu>
      </div>
      <nav aria-label={nav.journal} className="mt-4">
        <TabRow>
          {PARTS.map(({ id, href }) => (
            <Link
              key={id}
              href={href}
              aria-current={id === part ? "page" : undefined}
              className={TAB}
            >
              {t[id]}
            </Link>
          ))}
        </TabRow>
      </nav>
      <SaveCopy open={copying} onOpenChange={setCopying} />
    </div>
  );
}
