"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAccount } from "@/lib/account";

import { Loading } from "./loading";

/** The API checks every request. This only sends signed-out readers to the right page. */
export function RequireReader({ children }: { children: React.ReactNode }) {
  const account = useAccount();
  const router = useRouter();
  const path = usePathname();
  useEffect(() => {
    if (account.status === "out") router.replace(`/sign-in?next=${encodeURIComponent(path)}`);
  }, [account.status, path, router]);
  return account.status === "in" ? children : <Loading label="Opening your books" />;
}
