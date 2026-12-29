import type { Metadata } from "next";

import { JournalHead } from "@/components/journal-tabs";
import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

import { MemoryCenter } from "./memory-center";

export const metadata: Metadata = { title: "Journal" };

export default async function JournalPage({ searchParams }: PageProps<"/memory">) {
  const { book, show } = await searchParams;
  const part = show === "answers" ? "style" : "entries";
  return (
    <Page>
      <JournalHead part={part} />
      <div className={`${COLUMN} pt-6 md:pt-8`}>
        <RequireReader form="list">
          <MemoryCenter part={part} about={typeof book === "string" ? book : ""} />
        </RequireReader>
      </div>
    </Page>
  );
}
