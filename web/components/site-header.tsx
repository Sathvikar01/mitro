"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { Button } from "@/components/ui/button";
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
                className="aria-[current=page]:decoration-haldi hover:text-peacock px-3 py-2 underline decoration-transparent decoration-2 underline-offset-8 max-sm:px-2 max-[22rem]:px-1.5"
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
          </>
        ) : (
          <Link href="/sign-in" className="hover:text-peacock px-3 py-2">
            Sign in
          </Link>
        )}
      </nav>
      <ThemeToggle />
    </header>
  );
}
