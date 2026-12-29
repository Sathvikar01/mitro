"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, ViewTransition } from "react";

import { Wordmark } from "@/components/brand";
import { keepPath } from "@/components/keep-guest";
import { HistoryIcon, JournalIcon, LibraryIcon, SettingsIcon, TodayIcon } from "@/components/icons";
import { buttonVariants } from "@/components/ui/button";
import { useAccount } from "@/lib/account";
import { COLUMN } from "@/lib/column";
import { useWords } from "@/lib/words";
import { ENTRY } from "@/lib/words/entry";
import { NAV } from "@/lib/words/nav";

/** The four places of the app. The tab bar of a phone has the same ones. */
export const LINKS = [
  { href: "/today", name: "today", icon: TodayIcon },
  { href: "/library", name: "library", icon: LibraryIcon },
  { href: "/memory", name: "journal", icon: JournalIcon },
  { href: "/history", name: "history", icon: HistoryIcon },
] as const;

/**
 * `water`: the header lies on the water of the first view. `quiet`: only the name, for the setup,
 * where the other places are still empty.
 */
export function SiteHeader({ water = false, quiet = false }: { water?: boolean; quiet?: boolean }) {
  const account = useAccount();
  const path = usePathname();
  const { t, lang } = useWords(NAV);
  const { t: entry } = useWords(ENTRY);
  const guest = account.status === "in" && account.guest;
  const signedIn = account.status === "in";
  return (
    <header className={water ? "text-on-water relative z-10" : "border-rule border-b"}>
      <div className={`${COLUMN} flex h-16 items-center justify-between md:h-18`}>
        <Link
          href={signedIn ? "/today" : "/"}
          aria-label="Mitro"
          className="text-teal wet:text-on-water rounded-sm"
        >
          <Wordmark water={water} />
        </Link>
        {quiet ? null : signedIn ? (
          <>
            <nav aria-label="Main" className="hidden h-full items-center gap-1 md:flex lg:gap-2">
              {LINKS.map(({ href, name, icon: Icon }) => {
                const selected = path === href || (href === "/memory" && path === "/connections");
                return (
                  <Link
                    key={href}
                    href={href}
                    aria-current={selected ? "page" : undefined}
                    className="text-soft wet:not-aria-[current=page]:text-on-water aria-[current=page]:text-on-aqua text-small relative flex h-11 items-center gap-2 rounded-lg px-3 font-medium transition-colors hover:bg-current/8"
                  >
                    {selected && (
                      <ViewTransition name="nav-place" share="nav-place" default="none">
                        <span className="chosen absolute inset-0 rounded-lg" />
                      </ViewTransition>
                    )}
                    {/* On a tablet the way to keep the books needs the room of the icons. */}
                    <Icon className={guest ? "relative md:max-lg:hidden" : "relative"} />{" "}
                    <span lang={lang} className="relative">
                      {t[name]}
                    </span>
                  </Link>
                );
              })}
            </nav>
            <div className="flex min-w-0 items-center gap-1">
              {guest && (
                <Link
                  href={keepPath(path)}
                  lang={lang}
                  className="text-voice wet:text-on-water text-small flex h-11 min-w-0 items-center rounded-lg px-3 text-right font-medium hover:underline"
                >
                  <span className="line-clamp-2 leading-tight">{entry.savePlace}</span>
                </Link>
              )}
              <Link
                href="/settings"
                aria-label="Settings"
                title="Settings"
                aria-current={path === "/settings" ? "page" : undefined}
                className={buttonVariants({
                  variant: "ghost",
                  className:
                    "aria-[current=page]:bg-wash text-ink wet:text-on-water -mr-2 min-w-11 gap-3 px-2",
                })}
              >
                <SettingsIcon />
                {!guest && (
                  <span
                    aria-hidden
                    className="bg-wash text-voice border-rule grid size-8 place-items-center rounded-full border text-sm font-semibold uppercase"
                  >
                    {account.email.slice(0, 1)}
                  </span>
                )}
              </Link>
            </div>
          </>
        ) : (
          account.status === "out" &&
          path !== "/sign-in" && (
            <Link
              href="/sign-in"
              className="hover:bg-ink/5 -mr-4 flex h-11 items-center rounded-lg px-4 font-medium"
            >
              Sign in
            </Link>
          )
        )}
      </div>
    </header>
  );
}

/** The frame of a page. Its content comes up a little when the reader moves here. */
export function Page({
  children,
  water = false,
  className = "",
}: {
  children: ReactNode;
  /** The page puts the header on its own water. */
  water?: boolean;
  className?: string;
}) {
  return (
    <>
      {!water && <SiteHeader />}
      <ViewTransition enter="page-in" exit="page-out" default="none">
        <main className={`pb-32 md:pb-24 ${className}`}>{children}</main>
      </ViewTransition>
    </>
  );
}
