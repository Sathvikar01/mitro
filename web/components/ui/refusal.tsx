"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { keepPath } from "@/components/keep-guest";
import { ApiError, messageOf } from "@/lib/api";
import { problemIn } from "@/lib/briefing-words";
import { cn } from "@/lib/utils";
import { useWords } from "@/lib/words";
import { SHARED } from "@/lib/words/pages";

/** The server says no to a guest: the way on is an account. */
const needsAccount = (error: unknown) =>
  error instanceof ApiError && (error.code === "account_needed" || error.code === "guest_limit");

/** Why something did not work, in the language of the reader, with the way on when there is one. */
export function Refusal({ error, className }: { error: unknown; className?: string }) {
  const { t, lang } = useWords(SHARED);
  const path = usePathname();
  if (!error) return null;
  const guest = needsAccount(error);
  return (
    <div role="alert" lang={lang} className={cn(guest ? "text-ink" : "text-brick", className)}>
      <p>
        {lang === "en" ? messageOf(error) : guest ? t.needAccount : problemIn(lang, error)}{" "}
        {guest && (
          <Link href={keepPath(path)} className="link tap font-medium">
            {t.createAccount}
          </Link>
        )}
      </p>
    </div>
  );
}
