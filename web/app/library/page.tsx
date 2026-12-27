import type { Metadata } from "next";

import { Band } from "@/components/band";
import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

import { Library } from "./library";

export const metadata: Metadata = { title: "Library" };

export default function LibraryPage() {
  return (
    <Page water>
      <Band title="Library">Every book that you can read here. Your place stays in each one.</Band>
      <div className={`${COLUMN} pt-10 md:pt-14`}>
        <RequireReader>
          <Library />
        </RequireReader>
      </div>
    </Page>
  );
}
