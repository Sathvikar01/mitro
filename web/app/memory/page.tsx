import type { Metadata } from "next";

import { RequireReader } from "@/components/require-reader";
import { SiteHeader } from "@/components/site-header";

import { MemoryCenter } from "./memory-center";

export const metadata: Metadata = { title: "Memory" };

export default function MemoryPage() {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto max-w-3xl px-4 pt-8 pb-24 sm:px-8">
        <RequireReader>
          <MemoryCenter />
        </RequireReader>
      </main>
    </>
  );
}
