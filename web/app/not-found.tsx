import type { Metadata } from "next";
import Link from "next/link";

import { Band } from "@/components/band";
import { Page } from "@/components/site-header";
import { buttonVariants } from "@/components/ui/button";
import { COLUMN } from "@/lib/column";

export const metadata: Metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <Page water>
      <Band title="This page is not in the book">
        The address is wrong, or the page has moved. Your books and your place are safe.
      </Band>
      <div className={`${COLUMN} pt-10`}>
        <Link href="/today" className={buttonVariants({ size: "lg" })}>
          Go to Today
        </Link>
      </div>
    </Page>
  );
}
