import type { Metadata } from "next";

import { Band } from "@/components/band";
import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";
import { COLUMN } from "@/lib/column";

import { Connections } from "./connections";

export const metadata: Metadata = { title: "Connections" };

export default function ConnectionsPage() {
  return (
    <Page water>
      <Band title="Connections">
        An experiment. Mitro looks for the same human situation in two of your books, only in pages
        that you have read. The rest is a guess, and you can remove it.
      </Band>
      <div className={`${COLUMN} pt-10 md:pt-14`}>
        <RequireReader>
          <Connections />
        </RequireReader>
      </div>
    </Page>
  );
}
