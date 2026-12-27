import type { Metadata } from "next";
import Link from "next/link";

import { Wordmark } from "@/components/brand";
import { Water } from "@/components/water";

import { SignInForm } from "./sign-in-form";

export const metadata: Metadata = { title: "Sign in" };

export default async function SignInPage({ searchParams }: PageProps<"/sign-in">) {
  const { next, new: isNew } = await searchParams;
  // Only a path on this site: "//other.site" and full URLs are not accepted.
  const target = typeof next === "string" && /^\/[a-z]/.test(next) ? next : "/today";
  return (
    <div className="grid min-h-dvh grid-rows-[auto_1fr] lg:grid-cols-2 lg:grid-rows-1">
      <div className="on-water flex flex-col justify-between gap-10 px-5 pt-5 pb-10 sm:px-10 lg:px-12 lg:py-10">
        <Water />
        <Link href="/" className="flex min-h-11 items-center self-start">
          <Wordmark second="var(--leaf)" />
        </Link>
        <p className="display text-title lg:text-hero max-w-[14ch] text-balance max-lg:max-w-none">
          Your book is where you left it.
        </p>
      </div>
      <main className="grid px-5 py-12 sm:px-10 lg:place-items-center">
        <div className="rise mx-auto w-full max-w-sm">
          <SignInForm next={target} isNew={isNew === "1"} />
        </div>
      </main>
    </div>
  );
}
