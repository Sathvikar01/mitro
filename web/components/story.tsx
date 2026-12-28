"use client";

import Link from "next/link";
import { type CSSProperties, useEffect, useRef } from "react";

import { Logo } from "@/components/brand";
import { SiteHeader } from "@/components/site-header";
import { buttonVariants } from "@/components/ui/button";
import { VoicePlayer } from "@/components/voice/player";
import { Water } from "@/components/water";

/** The scene does not follow the scroll here. The style sheet has the same condition. */
const STILL = "(prefers-reduced-motion: reduce), (max-height: 33.99rem)";

const RINGS = Array.from({ length: 13 }, (_, ring) => ring);

async function example() {
  const response = await fetch("/kannada-answer.mp3");
  if (!response.ok) throw new Error("The sound did not load.");
  return response.blob();
}

/**
 * The first view: a book on water. It opens while the visitor scrolls, a line is marked, and one
 * real question gets its real answer. The scroll only sets one number, and the style sheet does
 * the rest.
 */
export function Story() {
  const story = useRef<HTMLElement>(null);
  useEffect(() => {
    const scene = story.current!;
    const still = window.matchMedia(STILL);
    let frame = 0;
    const measure = () => {
      frame = 0;
      if (still.matches) return scene.style.removeProperty("--p");
      const way = scene.offsetHeight - window.innerHeight;
      const gone = Math.min(1, Math.max(0, -scene.getBoundingClientRect().top / way));
      scene.style.setProperty("--p", gone.toFixed(4));
    };
    const plan = () => {
      frame ||= requestAnimationFrame(measure);
    };
    measure();
    window.addEventListener("scroll", plan, { passive: true });
    window.addEventListener("resize", plan);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", plan);
      window.removeEventListener("resize", plan);
    };
  }, []);

  return (
    <section ref={story} className="story">
      <div className="stage on-water">
        <Water />
        <SiteHeader water />
        <div
          onFocus={(event) => {
            // The promise has left the view when the visitor tabs back to its button. A click also
            // gives focus, and then the button must not move away from the pointer.
            if (!event.target.matches(":focus-visible")) return;
            const { top } = story.current!.getBoundingClientRect();
            if (top < -40) window.scrollBy({ top });
          }}
          className="story-head pointer-events-none absolute inset-x-0 top-18 mx-auto max-w-[90rem] px-5 pt-[clamp(1rem,5svh,4rem)] sm:px-8 lg:top-1/2 lg:-translate-y-1/2 lg:px-12 lg:pt-0"
        >
          <h1 className="display text-hero">
            <span className="line">
              <span>Read in English.</span>
            </span>
            <span className="line" style={{ "--i": 1 } as CSSProperties}>
              <span>Ask in Kannada.</span>
            </span>
          </h1>
          <p
            className="rise text-lead mt-5 max-w-[34ch] text-pretty lg:mt-8"
            style={{ "--i": 5 } as CSSProperties}
          >
            Mark a line you do not follow and ask about it, by voice, in English or ten Indian
            languages.
          </p>
          <div className="rise mt-6 lg:mt-9" style={{ "--i": 6 } as CSSProperties}>
            <Link
              href="/today"
              className={buttonVariants({
                size: "lg",
                className: "pointer-events-auto [--fill:var(--leaf)]",
              })}
            >
              Start reading
            </Link>
          </div>
        </div>

        <div className="tome">
          <div className="tome-block" />
          <div className="tome-sheet" />
          <div className="tome-leaf">
            <div className="font-book px-[9cqw] pt-[10cqw] text-[max(4.35cqw,0.8rem)] leading-[1.55]">
              <p>
                There was nothing so very remarkable in that; nor did Alice think it so very much
                out of the way to hear the Rabbit say to itself, “Oh dear! Oh dear! I shall be
                late!”; but when the Rabbit actually{" "}
                <mark className="story-mark">took a watch out of its waistcoat-pocket</mark>, and
                looked at it, and then hurried on, Alice started to her feet, for it flashed across
                her mind that she had never before seen a rabbit with either a waistcoat-pocket, or
                a watch to take out of it.
              </p>
            </div>
          </div>
          <div className="tome-page" aria-hidden>
            <div />
            <div className="tome-back grid place-items-center text-center">
              <div>
                <Logo className="mx-auto h-[9cqw] text-[#163d3c]" second="#80d1cf" />
                <p className="mt-[9cqw] text-[4.6cqw] text-[#536664]">Chapter one</p>
                <p className="font-book mt-[2cqw] text-[9.5cqw] leading-tight">
                  Down the
                  <br />
                  Rabbit-Hole
                </p>
              </div>
            </div>
          </div>
          <div className="tome-page" data-first="true">
            <div />
            <div className="tome-back" />
          </div>
          <div className="tome-cover" aria-hidden>
            <div className="tome-front">
              <svg viewBox="0 0 100 136" className="absolute inset-0 h-full w-full" fill="none">
                {RINGS.map((ring) => (
                  <circle
                    key={ring}
                    cx={62}
                    cy={84}
                    r={2.5 + ring * 4.6 + ring * ring * 0.45}
                    stroke="#80d1cf"
                    strokeWidth={0.8 - ring * 0.035}
                    opacity={0.95 - ring * 0.06}
                  />
                ))}
              </svg>
              <p className="font-book absolute top-[11cqw] left-[11cqw] text-[12.5cqw] leading-[1.02] font-medium tracking-[-0.03em]">
                Alice’s
                <br />
                Adventures in
                <br />
                Wonderland
              </p>
              <p className="absolute bottom-[10cqw] left-[11cqw] text-[5cqw]">Lewis Carroll</p>
            </div>
            <div className="tome-inside" />
          </div>
        </div>

        <aside
          onFocus={() => {
            // A keyboard can reach the player before the scroll shows it.
            const scene = story.current!;
            if (Number(getComputedStyle(scene).getPropertyValue("--p")) > 0.8) return;
            const way = scene.offsetHeight - window.innerHeight;
            window.scrollTo({ top: scene.offsetTop + way * 0.9 });
          }}
          aria-label="A real question and its answer"
          className="story-note max-lg:bg-leaf max-lg:text-ink max-lg:rounded-xl max-lg:p-5 max-lg:opacity-(--ask) max-lg:shadow-(--lift)"
        >
          <div className="story-ask">
            <p lang="kn" className="font-book text-[clamp(1.125rem,1.5vw,1.6rem)] leading-snug">
              ಮೊಲ ತನ್ನ ಜೇಬಿನಿಂದ ಏನು ತೆಗೆಯಿತು?
            </p>
            <p className="mt-1 max-lg:text-[0.9375rem]">
              “What did the rabbit take out of its pocket?”
            </p>
          </div>
          <div className="story-answer lg:bg-leaf lg:text-ink mt-4 lg:mt-7 lg:rounded-xl lg:p-6 lg:shadow-(--lift)">
            <p
              lang="kn"
              className="font-book text-voice text-[1.0625rem] leading-relaxed lg:text-[1.1875rem]"
            >
              ಮೊಲ ತನ್ನ ಸೊಂಟದ ಜೇಬಿನಿಂದ ಒಂದು ಗಡಿಯಾರವನ್ನು ತೆಗೆಯಿತು. ಆ ಗಡಿಯಾರವನ್ನು ನೋಡಿ ಆಲಿಸ್ ಆಶ್ಚರ್ಯಚಕಿತಳಾದಳು.
            </p>
            <VoicePlayer load={example} name="Listen in Kannada" className="mt-4" />
            <p className="text-soft text-small mt-3 max-lg:hidden">
              A real answer from Mitro, in its real voice.
            </p>
          </div>
        </aside>
      </div>
    </section>
  );
}
