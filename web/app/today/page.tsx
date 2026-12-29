import type { Metadata } from "next";

import { RequireReader } from "@/components/require-reader";
import { Page } from "@/components/site-header";

import { Today } from "./today";

export const metadata: Metadata = { title: "Today" };

export default function TodayPage() {
  return (
    <Page water className="max-md:pb-20">
      <RequireReader>
        <Today />
      </RequireReader>
    </Page>
  );
}
