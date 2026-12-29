import type { Metadata } from "next";

import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

import { Settings, SettingsHead } from "./settings";

export const metadata: Metadata = { title: "Settings" };

export default function SettingsPage() {
  return (
    <Page>
      <SettingsHead />
      <div className={`${COLUMN} pt-6 md:pt-8`}>
        <RequireReader form="list">
          <Settings />
        </RequireReader>
      </div>
    </Page>
  );
}
