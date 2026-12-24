import type { Metadata } from "next";

import { RequireReader } from "@/components/require-reader";
import { SiteHeader } from "@/components/site-header";

import { Library } from "./library";

export const metadata: Metadata = { title: "Library" };

export default function LibraryPage() {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto max-w-4xl px-4 pt-8 pb-24 sm:px-8">
        <RequireReader>
          <Library />
        </RequireReader>
      </main>
    </>
  );
}
