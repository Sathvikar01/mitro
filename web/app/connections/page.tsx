import type { Metadata } from "next";

import { JournalHead } from "@/components/journal-tabs";
import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

import { Connections } from "./connections";

export const metadata: Metadata = { title: "Connections" };

export default function ConnectionsPage() {
  return (
    <Page>
      <JournalHead part="connections" />
      <div className={`${COLUMN} pt-6 md:pt-8`}>
        <RequireReader form="list">
          <Connections />
        </RequireReader>
      </div>
    </Page>
  );
}
