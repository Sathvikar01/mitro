import type { Metadata } from "next";
import Link from "next/link";

import { Wordmark } from "@/components/brand";
import { Water } from "@/components/water";

import { SampleBooks } from "./sample-books";
import { SignInForm } from "./sign-in-form";

export async function generateMetadata({ searchParams }: PageProps<"/sign-in">): Promise<Metadata> {
  return { title: (await searchParams).new === "1" ? "Create account" : "Sign in" };
}

export default async function SignInPage({ searchParams }: PageProps<"/sign-in">) {
  const { next, new: isNew } = await searchParams;
  // Only a path on this site: "//other.site" and full URLs are not accepted.
  const target = typeof next === "string" && /^\/[a-z]/.test(next) ? next : "/today";
  return (
    <div className="grid min-h-dvh grid-rows-[auto_1fr] md:grid-cols-2 md:grid-rows-1">
      <header className="on-water flex flex-col justify-between gap-6 px-6 py-4 sm:px-10 md:py-10 lg:px-14">
        <Water />
        <Link href="/" aria-label="Mitro" className="w-fit rounded-sm">
          <Wordmark water />
        </Link>
        <div className="my-auto max-md:hidden md:pb-11">
          <SampleBooks />
        </div>
      </header>
      <main className="grid items-center px-6 py-9 sm:px-10 md:py-14">
        <div className="mx-auto w-full max-w-[24rem]">
          <SignInForm
            key={isNew === "1" ? "create" : "sign-in"}
            next={target}
            isNew={isNew === "1"}
          />
        </div>
      </main>
    </div>
  );
}
