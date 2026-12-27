"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, ViewTransition } from "react";

import { Wordmark } from "@/components/brand";
import { HistoryIcon, JournalIcon, LibraryIcon, SettingsIcon, TodayIcon } from "@/components/icons";
import { buttonVariants } from "@/components/ui/button";
import { useAccount } from "@/lib/account";

const LINKS = [
  { href: "/today", name: "Today", icon: TodayIcon },
  { href: "/library", name: "Library", icon: LibraryIcon },
  { href: "/memory", name: "Journal", icon: JournalIcon },
  { href: "/history", name: "History", icon: HistoryIcon },
];

/** `water`: the header lies on the water of the first view. */
export function SiteHeader({ water = false }: { water?: boolean }) {
  const account = useAccount();
  const path = usePathname();
  const signedIn = account.status === "in";
  return (
    <>
      <header
        className={`mx-auto flex h-18 w-full max-w-[90rem] items-center gap-2 px-5 sm:px-8 lg:px-12 ${water ? "text-on-water relative z-10" : ""}`}
      >
        <Link href="/" aria-label="Mitro" className="mr-auto rounded-sm">
          <Wordmark second={water ? "var(--leaf)" : undefined} />
        </Link>
        {signedIn ? (
          <>
            <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
              {LINKS.map(({ href, name }) => (
                <Link
                  key={href}
                  href={href}
                  aria-current={path === href ? "page" : undefined}
                  className="relative flex h-11 items-center rounded-lg px-4 font-medium transition-opacity not-aria-[current=page]:opacity-80 hover:opacity-100"
                >
                  {name}
                  {path === href && (
                    <ViewTransition name="nav-line" share="nav-line" default="none">
                      <span className="absolute inset-x-4 bottom-1.5 h-0.5 rounded-full bg-current" />
                    </ViewTransition>
                  )}
                </Link>
              ))}
            </nav>
            <Link
              href="/settings"
              aria-label="Settings"
              aria-current={path === "/settings" ? "page" : undefined}
              className={buttonVariants({
                variant: "ghost",
                size: "icon",
                className: `-mr-2 text-current hover:bg-current/10 md:ml-2 ${path === "/settings" ? "bg-current/10" : ""}`,
              })}
            >
              <SettingsIcon />
            </Link>
          </>
        ) : (
          account.status === "out" &&
          path !== "/sign-in" && (
            <Link
              href="/sign-in"
              className="flex h-11 items-center rounded-lg px-4 font-medium hover:bg-current/10"
            >
              Sign in
            </Link>
          )
        )}
      </header>
      {signedIn && path !== "/" && <TabBar path={path} />}
    </>
  );
}

/** On a phone the four places are under the thumb. */
function TabBar({ path }: { path: string }) {
  return (
    <nav
      aria-label="Main"
      className="bg-paper border-rule fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t px-1 pb-[env(safe-area-inset-bottom)] [view-transition-name:tabs] md:hidden"
    >
      {LINKS.map(({ href, name, icon: Icon }) => (
        <Link
          key={href}
          href={href}
          aria-current={path === href ? "page" : undefined}
          className="group text-soft aria-[current=page]:text-ink flex h-16 flex-col items-center justify-center gap-0.5 text-[0.875rem] font-medium"
        >
          <span className="group-aria-[current=page]:bg-aqua flex h-7 w-13 items-center justify-center rounded-full transition-[background-color,transform] duration-300 ease-out group-active:scale-90 dark:group-aria-[current=page]:text-[#0f1b1b]">
            <Icon className="size-5.5" />
          </span>
          {name}
        </Link>
      ))}
    </nav>
  );
}

/** The frame of a page. Its content comes up a little when the reader moves here. */
export function Page({
  children,
  water = false,
  className = "",
}: {
  children: ReactNode;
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
