import type { Metadata } from "next";

import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

import { HistoryHead, ReadingHistory } from "./reading-history";

export const metadata: Metadata = { title: "History" };

export default function HistoryPage() {
  return (
    <Page>
      <HistoryHead />
      <div className={`${COLUMN} pt-6 md:pt-8`}>
        <RequireReader form="list">
          <ReadingHistory />
        </RequireReader>
      </div>
    </Page>
  );
}
