import type { Metadata } from "next";

import { Band } from "@/components/band";
import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

import { Settings } from "./settings";

export const metadata: Metadata = { title: "Settings" };

export default function SettingsPage() {
  return (
    <Page water>
      <Band title="Settings" />
      <div className={`${COLUMN} pt-10 md:pt-14`}>
        <RequireReader>
          <Settings />
        </RequireReader>
      </div>
    </Page>
  );
}
