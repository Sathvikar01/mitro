import Link from "next/link";
import type { ReactNode } from "react";

import { Logo, Wordmark } from "@/components/brand";
import { Example } from "@/components/example";
import {
  AskIcon,
  DownIcon,
  ExplainIcon,
  HighlightIcon,
  NoteIcon,
  TranslateIcon,
} from "@/components/icons";
import { Jacket } from "@/components/jacket";
import { MovingWater } from "@/components/moving-water";
import { SiteHeader } from "@/components/site-header";
import { StartLink, TrySample } from "@/components/start-link";
import { buttonVariants } from "@/components/ui/button";
import { Water } from "@/components/water";
import { COLUMN } from "@/lib/column";

import { SampleBooks } from "./sign-in/sample-books";

const REPOSITORY = "https://github.com/anantamlab/mitro";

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
                <p className="mt-5 text-lg text-pretty">
                  Ask by voice or text, in English or ten Indian languages.
                </p>
                <Actions />
                <p className="text-small mt-3">No account needed.</p>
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

        <Section title="How it works">
          <ol className="divide-rule divide-y">
            <Step
              number={1}
              title="Read, and mark a line"
              what="Open one of two classics, or bring your own book. Select the words that stop you. The tools come to the line."
            >
              <MarkedPage />
            </Step>
            <Step
              number={2}
              title="Ask, and check the answer"
              what="Ask the way you think. The answer stands beside the page, with the words of the book that it comes from. Press them to go to the line."
            >
              <Answer />
            </Step>
            <Step
              number={3}
              title="Come back to your place"
              what="Each day opens with a short briefing: where you stopped, and what happened there. Read it, or listen to it."
            >
              <Briefing />
            </Step>
          </ol>
        </Section>

        <Section title="Bring your own book" ruled>
          <div className="grid items-center gap-x-16 gap-y-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.35fr)]">
            <div className="max-w-[48ch] space-y-4 text-pretty">
              <p className="text-lead">
                Add an EPUB, a PDF or a TXT file of up to 4 MB. Mitro finds the chapters and draws a
                cover.
              </p>
              <p className="text-soft">
                Only you can see the book. You need a free account for this, and a PDF needs text
                that you can select.
              </p>
            </div>
            <div aria-hidden className="grid max-w-[30rem] grid-cols-3 gap-4 sm:gap-7">
              {OWN_BOOKS.map((book) => (
                <Jacket key={book.id} book={book} moves={false} />
              ))}
            </div>
          </div>
        </Section>

        <Section title="Answers you can check" ruled>
          <dl className="grid gap-x-12 gap-y-9 md:grid-cols-3">
            <Trust term="Only the pages you have read">
              Mitro searches the book up to your furthest page, and not past it. That keeps the end
              of the story back.
            </Trust>
            <Trust term="The source is under the answer">
              Each answer shows the words of the book it uses. When the book does not say it, Mitro
              tells you so.
            </Trust>
            <Trust term="You decide what it remembers">
              Your journal shows what Mitro remembers, and why. Correct it, stop using it, or delete
              it.
            </Trust>
          </dl>
        </Section>

        <Section title="Questions" ruled>
          <div className="border-rule divide-rule max-w-[46rem] divide-y border-y">
            <Question asked="Is Mitro free?">
              Yes, for now. There is no price and no card to enter. Answers and audio have a daily
              limit, so on some days you can read but must wait with your next question.
            </Question>
            <Question asked="Do I need an account?">
              No. You can read and ask at once. Your visit stays in this browser, and Mitro deletes
              it after 30 days without use. A free account keeps your books and notes, opens them on
              your other devices, and lets you ask more and add your own books.
            </Question>
            <Question asked="Which languages can I use?">
              Eleven: English, Kannada, Hindi, Telugu, Tamil, Malayalam, Marathi, Bengali, Gujarati,
              Punjabi and Odia. You can type or speak. No native speaker has reviewed the answers
              yet, so a sentence can sound wrong.
            </Question>
            <Question asked="Can an answer spoil the story?">
              It can, but it is rare. Mitro looks only at the part you have read, and a second check
              reads each sentence. The AI also knows famous books from its training, so a detail can
              still get through.
            </Question>
            <Question asked="What does Mitro store?">
              Your place, highlights, notes and questions, and what it remembers from them. It does
              not store recordings of your voice.{" "}
              <Link href="/privacy" className="link">
                Read about privacy
              </Link>
              .
            </Question>
          </div>
        </Section>

        <section aria-labelledby="start" className="on-water mt-8 md:mt-14">
          <div className={`${COLUMN} py-16 md:py-24`}>
            <h2 id="start" className="display text-page max-w-[18ch]">
              Open a book. Ask your first question.
            </h2>
            <Actions />
          </div>
        </section>
      </main>
      <footer className={`${COLUMN} py-8`}>
        <div className="flex flex-wrap items-end justify-between gap-x-10 gap-y-4">
          <div>
            <Wordmark />
            <p className="text-soft text-small mt-2 max-w-[46ch] text-pretty">
              Sarvam AI powers speech and translation. Answers may contain mistakes or spoilers.
            </p>
            <div className="text-soft text-small mt-1">
              <MovingWater />
            </div>
          </div>
          <nav aria-label="More about Mitro" className="text-small flex flex-wrap gap-x-7">
            {[
              ["/privacy", "Privacy"],
              ["/sign-in", "Sign in"],
              [REPOSITORY, "GitHub"],
            ].map(([href, name]) => (
              <Link
                key={href}
                href={href}
                className="inline-flex min-h-11 items-center font-medium hover:underline"
              >
                {name}
              </Link>
            ))}
          </nav>
        </div>
      </footer>
    </>
  );
}

/** The two ways in. The first one opens the reader’s own shelf, the second one a filled one. */
function Actions() {
  return (
    <div className="mt-6 flex flex-wrap gap-3">
      <StartLink className={buttonVariants({ size: "lg" })}>Start reading</StartLink>
      <TrySample className="border-on-water/70 text-on-water hover:border-on-water hover:bg-on-water/10" />
    </div>
  );
}

function Section({
  title,
  ruled = false,
  children,
}: {
  title: string;
  /** A line between two sections of plain text. */
  ruled?: boolean;
  children: ReactNode;
}) {
  return (
    <section className={`${COLUMN} ${ruled ? "mt-6 md:mt-10" : "mt-16 md:mt-24"}`}>
      <div className={ruled ? "border-rule border-t pt-14 md:pt-20" : ""}>
        <h2 className="display text-page">{title}</h2>
        <div className={ruled ? "mt-8 pb-8 md:mt-10 md:pb-10" : "mt-2 md:mt-4"}>{children}</div>
      </div>
    </section>
  );
}

function Step({
  number,
  title,
  what,
  children,
}: {
  number: number;
  title: string;
  what: string;
  children: ReactNode;
}) {
  return (
    <li className="grid items-center gap-x-16 gap-y-8 py-10 md:py-14 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.35fr)]">
      <div className="max-w-[44ch]">
        <h3 className="display text-title">
          <span className="text-aqua-line mr-3" aria-hidden>
            {number}
          </span>
          {title}
        </h3>
        <p className="text-soft mt-3 text-pretty">{what}</p>
      </div>
      {children}
    </li>
  );
}

const TOOLS = [
  [HighlightIcon, "Highlight"],
  [NoteIcon, "Note"],
  [ExplainIcon, "Explain"],
  [TranslateIcon, "Translate"],
  [AskIcon, "Ask"],
] as const;

/** A page of the book, and the tools of components/reader/selection-bar.tsx as a picture. */
function MarkedPage() {
  return (
    <figure
      aria-label="A page of a book with one marked sentence"
      className="bg-leaf rounded-xl p-5 shadow-(--lift) sm:p-8"
    >
      <figcaption className="text-soft text-small">The Home and the World, chapter 1</figcaption>
      <blockquote className="font-book mt-4 text-xl leading-relaxed text-pretty">
        He might possibly have thought that I was trying to earn merit secretly. But no, no! That
        had nothing to do with merit.{" "}
        <mark className="mark">It was my woman’s heart, which must worship in order to love.</mark>
      </blockquote>
      <div
        aria-hidden
        className="bg-teal text-on-teal mt-5 grid grid-cols-5 rounded-lg p-1 sm:flex sm:w-fit"
      >
        {TOOLS.map(([Icon, name]) => (
          <span
            key={name}
            className="sm:text-small flex min-h-11 items-center justify-center gap-2 px-3 max-sm:flex-col max-sm:gap-0.5 max-sm:px-0 max-sm:py-1 max-sm:text-xs"
          >
            <Icon className="size-4.5" />
            {name}
          </span>
        ))}
      </div>
    </figure>
  );
}

/** Question k13 of docs/reports/final-eval.json, word for word. */
function Answer() {
  return (
    <figure aria-label="A question in Kannada, its answer, and the words of the book">
      <p lang="kn" className="text-lead font-medium">
        ಬಿಮಲಾ ಮುಂಜಾನೆ ಗಂಡನ ಪಾದಧೂಳಿಯನ್ನು ತೆಗೆದುಕೊಳ್ಳುತ್ತಿದ್ದುದು ಪುಣ್ಯ ಸಂಪಾದನೆಗಾಗಿಯೇ?
      </p>
      <p className="text-soft text-small mt-1">
        “Did Bimala take the dust of her husband’s feet at dawn to earn merit?”
      </p>
      <p className="text-voice text-small mt-4 flex items-center gap-2 font-medium">
        <Logo className="h-4" /> Mitro
      </p>
      <p lang="kn" className="font-book text-voice mt-2 text-lg leading-relaxed">
        ಇಲ್ಲ, ಅದು ಪುಣ್ಯ ಸಂಪಾದನೆಗಾಗಿಯೇ ಆಗಿರಲಿಲ್ಲ. ಅದು ಅವಳ ಪ್ರೀತಿ ಮತ್ತು ಭಕ್ತಿಯ ಸಂಕೇತವಾಗಿತ್ತು, ಏಕೆಂದರೆ ಅವಳ ಹೆಣ್ಣಿನ ಮನಸ್ಸು
        ಪ್ರೀತಿಸಲು ಪೂಜಿಸಲೇಬೇಕಾಗಿತ್ತು.
      </p>
      <p className="text-soft mt-5 text-sm font-medium">From the book</p>
      <p className="font-book bg-wash mt-2 rounded-lg px-3 py-2.5">
        “That had nothing to do with merit. It was my woman’s heart, which must worship in order to
        love”
      </p>
    </figure>
  );
}

/** Briefing b01 of docs/reports/final-eval.json, without the sentence about its reader. */
function Briefing() {
  return (
    <figure
      aria-label="A briefing: the place, the scene and a question"
      className="font-book text-voice space-y-5 text-xl leading-relaxed text-pretty"
    >
      <p>You stopped in Alice’s Adventures in Wonderland, in the chapter The Pool of Tears.</p>
      <div>
        <p>
          Alice finds she has put on one of the Rabbit’s little white kid gloves. She measures
          herself by the table and finds she is now about two feet high and going on shrinking
          rapidly.
        </p>
        <p className="text-soft mt-1 text-base">
          “she was now about two feet high, and was going on shrinking rapidly”
        </p>
      </div>
      <p>Why did the fan she was holding cause her to shrink?</p>
    </figure>
  );
}

/** Files that a reader could add. The covers are the ones that Mitro draws for these titles. */
const OWN_BOOKS = [
  ["Gitanjali", "Rabindranath Tagore"],
  ["Middlemarch", "George Eliot"],
  ["Frankenstein", "Mary Shelley"],
].map(([title, author]) => ({ id: title, title, author, furthest_seq: null, passage_count: 1 }));

function Trust({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-lead font-medium text-balance">{term}</dt>
      <dd className="text-soft mt-2 max-w-[44ch] text-pretty">{children}</dd>
    </div>
  );
}

function Question({ asked, children }: { asked: string; children: ReactNode }) {
  return (
    <details className="group">
      <summary className="text-lead flex min-h-14 cursor-pointer list-none items-center justify-between gap-4 py-3 font-medium [&::-webkit-details-marker]:hidden">
        {asked}
        <DownIcon className="text-voice size-5 shrink-0 transition-transform duration-200 group-open:rotate-180" />
      </summary>
      <p className="text-soft max-w-[62ch] pb-6 text-pretty">{children}</p>
    </details>
  );
}
