"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type MouseEvent, type ReactNode, useActionState, useTransition } from "react";
import { useSWRConfig } from "swr";

import { LoadingIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { useAccount } from "@/lib/account";
import { ApiError, messageOf, send } from "@/lib/api";
import { startAsGuest } from "@/lib/guest";
import { cn } from "@/lib/utils";

/**
 * The way in. A visitor gets a private guest account and goes on at once. Without the script, or
 * when this project has no guests, it is a plain link to the sign-up page.
 */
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
  const router = useRouter();
  const [busy, startTransition] = useTransition();
  const signUp = `/sign-in?new=1&next=${encodeURIComponent(to)}`;

  function open(event: MouseEvent) {
    // A new tab is the choice of the reader. The browser opens the link there.
    if (known || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (busy) return;
    startTransition(async () => {
      const target = (await startAsGuest()) ? to : signUp;
      startTransition(() => router.push(target));
    });
  }

  return (
    <Link
      href={known ? to : signUp}
      onClick={open}
      aria-busy={busy}
      className={cn(className, "aria-busy:cursor-progress aria-busy:opacity-75")}
    >
      {busy && typeof children === "string" && <LoadingIcon />}
      {children}
    </Link>
  );
}

/** Mitro with a history of somebody else's reading. Each visitor gets a private copy of it. */
export function TrySample({ className, onStart }: { className?: string; onStart?: () => void }) {
  const account = useAccount();
  const router = useRouter();
  const { mutate } = useSWRConfig();
  // The action of a form: React keeps a press that comes before the script is ready.
  const [problem, action, busy] = useActionState<ReactNode>(async () => {
    if (!(await startAsGuest()))
      return (
        <>
          The sample did not open. Check your connection and try again, or{" "}
          <Link href="/sign-in?new=1" className="link">
            create a free account
          </Link>
          .
        </>
      );
    try {
      await send("POST", "/sample");
    } catch (error) {
      // This guest already reads something. That is what Today shows then.
      if (!(error instanceof ApiError && error.status === 409)) return messageOf(error);
    }
    await mutate(() => true, undefined); // The empty shelf from before the sample is not true now.
    router.push("/today");
    return null;
  }, null);

  // A reader with an account has a history of their own.
  if (account.status === "in" && !account.guest) return null;
  return (
    // Not in the action: what an action changes on the page shows only when it ends.
    <form action={action} onSubmit={onStart} className="contents">
      <Button type="submit" size="lg" variant="outline" disabled={busy} className={className}>
        {busy && <LoadingIcon />}
        Try the sample
      </Button>
      {problem && (
        <p role="alert" className="text-brick wet:text-on-water text-small basis-full text-pretty">
          {problem}
        </p>
      )}
    </form>
  );
}
