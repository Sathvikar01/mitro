"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { LINKS } from "@/components/site-header";
import { useAccount } from "@/lib/account";
import { useWords } from "@/lib/words";
import { NAV } from "@/lib/words/nav";

const PLACES: string[] = [...LINKS.map(({ href }) => href), "/settings", "/connections"];

/**
 * On a phone the four places are under the thumb. The bar is a child of the page itself: inside the
 * water it would lie under everything that comes after the water.
 */
export function TabBar() {
  const path = usePathname();
  const account = useAccount();
  const { t, lang } = useWords(NAV);
  if (account.status !== "in" || !PLACES.includes(path)) return null;
  return (
    <nav
      aria-label="Main"
      className="bg-leaf border-rule fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t px-1 pb-[env(safe-area-inset-bottom)] [view-transition-name:tabs] md:hidden"
    >
      {LINKS.map(({ href, name, icon: Icon }) => (
        <Link
          key={href}
          href={href}
          aria-current={
            path === href || (path === "/connections" && href === "/memory") ? "page" : undefined
          }
          className="group text-soft aria-[current=page]:text-voice flex h-16 flex-col items-center justify-center gap-0.5 text-[0.8rem] leading-tight font-medium"
        >
          <span className="group-aria-[current=page]:chosen flex h-7 w-13 items-center justify-center rounded-full transition-[background-color,transform] duration-200 ease-out group-active:scale-90">
            <Icon className="size-5.5" />
          </span>
          <span lang={lang}>{t[name]}</span>
        </Link>
      ))}
    </nav>
  );
}
