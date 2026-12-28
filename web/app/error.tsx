"use client";

import { PageHead } from "@/components/page-head";
import { Page } from "@/components/site-header";
import { Button } from "@/components/ui/button";
import { COLUMN } from "@/lib/column";

export default function Broken({ reset }: { error: Error; reset: () => void }) {
  return (
    <Page>
      <PageHead title="This page did not open">
        Something in Mitro went wrong. What you saved is safe. Try the page again.
      </PageHead>
      <div className={`${COLUMN} pt-10`}>
        <Button size="lg" onClick={reset}>
          Try again
        </Button>
      </div>
    </Page>
  );
}
