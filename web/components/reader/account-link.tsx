"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { buttonVariants } from "@/components/ui/button";
import { useWords } from "@/lib/words";
import { READER } from "@/lib/words/reader";

import { accountPath } from "./limit";

/** What helps a guest at a limit. */
export function AccountLink({ className }: { className?: string }) {
  const { t, lang } = useWords(READER);
  return (
    <Link href={accountPath(usePathname())} lang={lang} className={buttonVariants({ className })}>
      {t.account}
    </Link>
  );
}
