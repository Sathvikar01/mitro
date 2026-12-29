"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { CloseIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useAccount } from "@/lib/account";
import { useTab } from "@/lib/stored";
import { useWords } from "@/lib/words";
import { ENTRY } from "@/lib/words/entry";

/** Where a guest makes an account, and comes back from to the same page. */
export const keepPath = (path: string) => `/sign-in?new=1&next=${encodeURIComponent(path)}`;

/** Asks a guest to stay. "Not now" is an answer for the whole visit. */
export function KeepGuest({
  reason,
  className = "",
}: {
  /** Why now, in the language of the reader. */
  reason?: string;
  className?: string;
}) {
  const account = useAccount();
  const path = usePathname();
  const { t, lang } = useWords(ENTRY);
  const [dismissed, setDismissed] = useTab("mitro:keep-guest-later");
  if (account.status !== "in" || !account.guest || dismissed) return null;
  return (
    <aside
      lang={lang}
      className={`border-rule text-small flex items-center gap-x-3 border-y py-1 ${className}`}
    >
      <p className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2">
        <span>{reason ?? t.keepReason}</span>
        <Link
          href={keepPath(path)}
          className="link inline-flex min-h-11 items-center font-medium break-words"
        >
          {t.create}
        </Link>
      </p>
      <Button
        variant="ghost"
        size="icon"
        aria-label={t.dismiss}
        title={t.dismiss}
        className="-mr-2"
        onClick={() => setDismissed(true)}
      >
        <CloseIcon />
      </Button>
    </aside>
  );
}
