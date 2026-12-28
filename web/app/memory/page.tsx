import type { Metadata } from "next";

import { Band } from "@/components/band";
import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

import { MemoryCenter } from "./memory-center";

export const metadata: Metadata = { title: "Journal" };

export default async function JournalPage({ searchParams }: PageProps<"/memory">) {
  const { book } = await searchParams;
  return (
    <Page water>
      <Band title="Journal">
        What Mitro keeps from your own words, to answer you better. Every page is yours to correct
        or delete.
      </Band>
      <div className={`${COLUMN} pt-10 md:pt-14`}>
        <RequireReader>
          <MemoryCenter about={typeof book === "string" ? book : ""} />
        </RequireReader>
      </div>
    </Page>
  );
}
