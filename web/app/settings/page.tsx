import type { Metadata } from "next";

import { PageHead } from "@/components/page-head";
import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

import { Settings } from "./settings";

export const metadata: Metadata = { title: "Settings" };

export default function SettingsPage() {
  return (
    <Page>
      <PageHead title="Settings" />
      <div className={`${COLUMN} pt-6 md:pt-8`}>
        <RequireReader form="list">
          <Settings />
        </RequireReader>
      </div>
    </Page>
  );
}
