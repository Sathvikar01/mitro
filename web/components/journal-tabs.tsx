"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { COLUMN } from "@/lib/column";

const PARTS = [
  { href: "/memory", name: "Entries" },
  { href: "/connections", name: "Connections" },
];

/** The two parts of the journal: your own words, and what Mitro found between two books. */
export function JournalTabs() {
  const path = usePathname();
  return (
    <nav aria-label="Journal" className={`${COLUMN} mt-4`}>
      <div className="border-rule flex gap-6 border-b">
        {PARTS.map(({ href, name }) => (
          <Link
            key={href}
            href={href}
            aria-current={path === href ? "page" : undefined}
            className="text-soft hover:text-ink aria-[current=page]:border-teal aria-[current=page]:text-teal -mb-px flex h-11 items-center border-b-2 border-transparent font-medium transition-colors"
          >
            {name}
          </Link>
        ))}
      </div>
    </nav>
  );
}
