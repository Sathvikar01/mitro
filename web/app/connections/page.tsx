import type { Metadata } from "next";

import { RequireReader } from "@/components/require-reader";
import { SiteHeader } from "@/components/site-header";

import { Connections } from "./connections";

export const metadata: Metadata = { title: "Connections" };

export default function ConnectionsPage() {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto max-w-4xl px-4 pt-8 pb-24 sm:px-8">
        <RequireReader>
          <Connections />
        </RequireReader>
      </main>
    </>
  );
}
