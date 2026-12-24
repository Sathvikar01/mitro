import type { Metadata } from "next";

import { RequireReader } from "@/components/require-reader";
import { SiteHeader } from "@/components/site-header";

import { ReadingHistory } from "./reading-history";

export const metadata: Metadata = { title: "History" };

export default function HistoryPage() {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto max-w-3xl px-4 pt-8 pb-24 sm:px-8">
        <RequireReader>
          <ReadingHistory />
        </RequireReader>
      </main>
    </>
  );
}
