"use client";

import { Settings } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { Button, buttonVariants } from "@/components/ui/button";
import { useAccount } from "@/lib/account";
import { supabase } from "@/lib/supabase";

import { ThemeToggle } from "./theme-toggle";

const LINKS = [
  { href: "/library", name: "Library" },
  { href: "/history", name: "History" },
  { href: "/memory", name: "Memory" },
];

export function SiteHeader() {
  const account = useAccount();
  const path = usePathname();
  return (
    <header className="mx-auto flex h-16 w-full max-w-6xl items-center gap-1 px-4 sm:px-8">
      <Link href="/" className="font-book mr-auto text-xl">
        Serene<span className="max-[26rem]:sr-only"> Reads</span>
      </Link>
      <nav aria-label="Main" className="flex items-center">
        {account.status === "in" ? (
          <>
            {LINKS.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                aria-current={path === link.href ? "page" : undefined}
                className="aria-[current=page]:decoration-haldi hover:text-peacock px-3 py-2 underline decoration-transparent decoration-2 underline-offset-8 max-sm:px-2 max-[26rem]:px-1 max-[26rem]:text-[0.9375rem]"
              >
                {link.name}
              </Link>
            ))}
            <Button
              variant="ghost"
              className="text-ink-soft hidden text-base font-normal sm:inline-flex"
              onClick={() => supabase.auth.signOut()}
            >
              Sign out
            </Button>
            <Link
              href="/settings"
              aria-label="Settings"
              aria-current={path === "/settings" ? "page" : undefined}
              className={buttonVariants({
                variant: "ghost",
                size: "icon",
                className: "aria-[current=page]:text-peacock",
              })}
            >
              <Settings />
            </Link>
          </>
        ) : (
          <Link href="/sign-in" className="hover:text-peacock px-3 py-2">
            Sign in
          </Link>
        )}
      </nav>
      {/* A small screen has no room for it. Settings has the same button. */}
      <div className={account.status === "in" ? "max-sm:hidden" : undefined}>
        <ThemeToggle />
      </div>
    </header>
  );
}
