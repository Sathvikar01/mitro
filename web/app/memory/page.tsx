import type { Metadata } from "next";

import { JournalTabs } from "@/components/journal-tabs";
import { PageHead } from "@/components/page-head";
import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

import { MemoryCenter } from "./memory-center";

export const metadata: Metadata = { title: "Journal" };

export default async function JournalPage({ searchParams }: PageProps<"/memory">) {
  const { book } = await searchParams;
  return (
    <Page>
      <PageHead title="Journal" />
      <JournalTabs />
      <div className={`${COLUMN} pt-6 md:pt-8`}>
        <RequireReader form="list">
          <MemoryCenter about={typeof book === "string" ? book : ""} />
        </RequireReader>
      </div>
    </Page>
  );
}
