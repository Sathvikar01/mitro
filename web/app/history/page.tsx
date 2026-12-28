import type { Metadata } from "next";

import { PageHead } from "@/components/page-head";
import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

import { ReadingHistory } from "./reading-history";

export const metadata: Metadata = { title: "History" };

export default function HistoryPage() {
  return (
    <Page>
      <PageHead title="History" />
      <div className={`${COLUMN} pt-6 md:pt-8`}>
        <RequireReader form="list">
          <ReadingHistory />
        </RequireReader>
      </div>
    </Page>
  );
}
