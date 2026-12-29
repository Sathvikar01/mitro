"use client";

import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useEffect } from "react";
import useSWR from "swr";

import { useAccount } from "@/lib/account";
import type { Profile } from "@/lib/types";

import { LoadingScreen } from "./loading-screen";

/** The API checks every request. This only sends signed-out readers to the right page. */
export function RequireReader({ children }: { children: ReactNode }) {
  const account = useAccount();
  const signedIn = account.status === "in";
  // The profile has the language of the page. Without it, English words would turn into others.
  const { data: me, error } = useSWR<Profile>(signedIn ? "/me" : null);
  const router = useRouter();
  const path = usePathname();
  useEffect(() => {
    if (account.status !== "out") return;
    // A link goes to a place in a book (?at=) or to a memory (#id). The hash of a link from an
    // email can hold a token or an error, and that does not belong in an address.
    const { search, hash } = window.location;
    const next = path + search + (/^#[\w-]+$/.test(hash) ? hash : "");
    router.replace(`/sign-in?next=${encodeURIComponent(next)}`);
  }, [account.status, path, router]);
  return (
    <LoadingScreen ready={signedIn && Boolean(me ?? error)}>{signedIn && children}</LoadingScreen>
  );
}
