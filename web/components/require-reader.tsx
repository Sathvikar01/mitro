"use client";

import { usePathname, useRouter } from "next/navigation";
import { type ComponentProps, type ReactNode, useEffect } from "react";

import { useAccount } from "@/lib/account";

import { Loading } from "./loading";

/** The API checks every request. This only sends signed-out readers to the right page. */
export function RequireReader({
  children,
  form,
}: {
  children: ReactNode;
  form?: ComponentProps<typeof Loading>["form"];
}) {
  const account = useAccount();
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
  return account.status === "in" ? children : <Loading label="Opening Mitro" form={form} />;
}
