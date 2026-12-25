import type { Metadata } from "next";

import { RequireReader } from "@/components/require-reader";
import { SiteHeader } from "@/components/site-header";

import { Settings } from "./settings";

export const metadata: Metadata = { title: "Settings" };

export default function SettingsPage() {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto max-w-3xl px-4 pt-8 pb-24 sm:px-8">
        <RequireReader>
          <Settings />
        </RequireReader>
      </main>
    </>
  );
}
