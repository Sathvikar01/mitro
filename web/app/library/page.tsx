import type { Metadata } from "next";

import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

import { Library } from "./library";

export const metadata: Metadata = { title: "Library" };

export default function LibraryPage() {
  return (
    <Page>
      <div className={`${COLUMN} pt-6 md:pt-9`}>
        <RequireReader form="shelf">
          <Library />
        </RequireReader>
      </div>
    </Page>
  );
}
