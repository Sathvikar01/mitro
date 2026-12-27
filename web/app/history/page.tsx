import type { Metadata } from "next";

import { Band } from "@/components/band";
import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

import { ReadingHistory } from "./reading-history";

export const metadata: Metadata = { title: "History" };

export default function HistoryPage() {
  return (
    <Page water>
      <Band title="History">
        Only what really happened while you read. If you delete something, what Mitro remembers from
        it goes too.
      </Band>
      <div className={`${COLUMN} pt-10 md:pt-14`}>
        <RequireReader>
          <ReadingHistory />
        </RequireReader>
      </div>
    </Page>
  );
}
