import type { Metadata } from "next";

import { SiteHeader } from "@/components/site-header";

import { SignInForm } from "./sign-in-form";

export const metadata: Metadata = { title: "Sign in" };

export default async function SignInPage({ searchParams }: PageProps<"/sign-in">) {
  const { next } = await searchParams;
  // Only a path on this site: "//other.site" and full URLs are not accepted.
  const target = typeof next === "string" && /^\/[a-z]/.test(next) ? next : "/library";
  return (
    <>
      <SiteHeader />
      <main className="mx-auto max-w-sm px-5 pt-12 pb-20">
        <SignInForm next={target} />
      </main>
    </>
  );
}
