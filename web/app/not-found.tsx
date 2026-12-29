import type { Metadata } from "next";
import Link from "next/link";

import { Jacket } from "@/components/jacket";
import { PageHead } from "@/components/page-head";
import { Page } from "@/components/site-header";
import { StartLink } from "@/components/start-link";
import { buttonVariants } from "@/components/ui/button";
import { COLUMN } from "@/lib/column";

import { ALICE, HOME } from "./sign-in/sample-books";

export const metadata: Metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <Page>
      <PageHead title="This page is not in the book">
        The address is wrong, or the page has moved. Your books and your place are safe.
      </PageHead>
      <div className={`${COLUMN} pt-10 md:pt-14`}>
        <p className="font-medium">Two books are always open here.</p>
        <StartLink to="/library" className="mt-5 block w-fit rounded-sm">
          <span className="sr-only">Open the two books in the library</span>
          <span className="flex gap-6 sm:gap-10">
            {[ALICE, HOME].map((book) => (
              <span key={book.id} className="opens block w-[min(38vw,11rem)]">
                <Jacket book={book} moves={false} sizes="(min-width: 30rem) 11rem, 38vw" />
              </span>
            ))}
          </span>
        </StartLink>
        <div className="mt-10 flex flex-wrap gap-3">
          <StartLink to="/library" className={buttonVariants({ size: "lg" })}>
            Open the library
          </StartLink>
          <Link href="/" className={buttonVariants({ size: "lg", variant: "outline" })}>
            Go to the home page
          </Link>
        </div>
      </div>
    </Page>
  );
}
