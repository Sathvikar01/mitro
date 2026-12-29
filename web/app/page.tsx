import { Wordmark } from "@/components/brand";
import { Example } from "@/components/example";
import { MovingWater } from "@/components/moving-water";
import { SiteHeader } from "@/components/site-header";
import { StartLink } from "@/components/start-link";
import { buttonVariants } from "@/components/ui/button";
import { Water } from "@/components/water";
import { COLUMN } from "@/lib/column";

import { SampleBooks } from "./sign-in/sample-books";

export default function LandingPage() {
  return (
    <>
      <main>
        <div className="on-water">
          <Water />
          <SiteHeader water />
          <div className={`${COLUMN} pb-9 md:pb-14`}>
            <section className="grid items-center gap-x-6 pt-6 pb-9 md:grid-cols-[1.85fr_1fr] md:pt-10 md:pb-14">
              <div>
                <h1 className="display text-[clamp(1.65rem,8.8vw,3.7rem)] leading-[1.04] md:text-[clamp(2.3rem,4.4vw,3.8rem)]">
                  <span className="line">
                    <span>Read in English.</span>
                  </span>{" "}
                  <span className="line">
                    <span className="[--i:1]">Ask in your language.</span>
                  </span>
                </h1>
                <p className="mt-5 text-lg">Ask by voice or text in 11 languages.</p>
                <div className="mt-6">
                  <StartLink
                    className={buttonVariants({
                      size: "lg",
                      className: "max-[24rem]:px-3 max-[24rem]:text-sm",
                    })}
                  >
                    Start reading
                  </StartLink>
                </div>
              </div>
              <StartLink to="/library" className="opens block rounded-lg max-md:hidden">
                <span className="sr-only">Open the two classics in the library</span>
                <SampleBooks />
              </StartLink>
            </section>
            <section aria-label="A question and its answer">
              <Example />
            </section>
          </div>
        </div>
      </main>
      <footer className={`${COLUMN} py-8`}>
        <div className="flex flex-wrap items-end justify-between gap-x-10 gap-y-4">
          <div>
            <Wordmark />
            <p className="text-soft text-small mt-2 max-w-[46ch] text-pretty">
              Sarvam AI powers speech and translation. Answers may contain mistakes or spoilers.
            </p>
          </div>
          <MovingWater />
        </div>
      </footer>
    </>
  );
}
