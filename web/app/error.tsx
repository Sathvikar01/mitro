"use client";

import Link from "next/link";

import { PageHead } from "@/components/page-head";
import { Page } from "@/components/site-header";
import { Button, buttonVariants } from "@/components/ui/button";
import { COLUMN } from "@/lib/column";

export default function Broken({ reset }: { error: Error; reset: () => void }) {
  return (
    <Page>
      <PageHead title="This page did not open">
        Something in Mitro went wrong. What you saved is safe. Try the page again.
      </PageHead>
      <div className={`${COLUMN} flex flex-wrap gap-3 pt-10`}>
        <Button size="lg" onClick={reset}>
          Try again
        </Button>
        <Link href="/today" className={buttonVariants({ size: "lg", variant: "outline" })}>
          Go to Today
        </Link>
      </div>
    </Page>
  );
}
