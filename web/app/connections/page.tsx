import type { Metadata } from "next";

import { JournalTabs } from "@/components/journal-tabs";
import { PageHead } from "@/components/page-head";
import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

import { Connections } from "./connections";

export const metadata: Metadata = { title: "Connections" };

export default function ConnectionsPage() {
  return (
    <Page>
      <PageHead title="Journal" />
      <JournalTabs />
      <div className={`${COLUMN} pt-6 md:pt-8`}>
        <RequireReader form="list">
          <h2 className="sr-only">Connections</h2>
          <p className="text-soft max-w-[65ch] text-pretty">
            Passages from two of your books that Mitro thinks belong together. It can be wrong.
          </p>
          <Connections />
        </RequireReader>
      </div>
    </Page>
  );
}
