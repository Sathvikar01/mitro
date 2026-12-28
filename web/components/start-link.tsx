"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { useAccount } from "@/lib/account";

/** The way in. A visitor makes an account first, and then comes to the same place. */
export function StartLink({
  to = "/today",
  className,
  children,
}: {
  to?: string;
  className?: string;
  children: ReactNode;
}) {
  const known = useAccount().status === "in";
  return (
    <Link href={known ? to : `/sign-in?new=1&next=${encodeURIComponent(to)}`} className={className}>
      {children}
    </Link>
  );
}
