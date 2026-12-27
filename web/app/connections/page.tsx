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
        An experiment. Mitro puts two passages that you have read side by side. The quotes are from
        the books. The connection is a guess.
      </Band>
      <div className={`${COLUMN} pt-10 md:pt-14`}>
        <RequireReader>
          <Connections />
        </RequireReader>
      </div>
    </Page>
  );
}
