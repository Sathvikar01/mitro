import Link from "next/link";

import { SampleAudio } from "@/components/sample-audio";
import { SiteHeader } from "@/components/site-header";
import { buttonVariants } from "@/components/ui/button";

const PROMISES = [
  {
    title: "It answers from your pages",
    text: "Mitro searches only the pages up to your place, and an answer about the book quotes the words it uses. If the pages do not say, it is made to tell you so.",
  },
  {
    title: "It tries not to spoil the story",
    text: "Mitro searches no further than your place, and we check answers for names you have not met yet. A language model can still remember a famous book, so no check is perfect.",
  },
  {
    title: "It keeps what you did",
    text: "Your place, highlights, notes and questions wait for you on every device. You can delete any of them.",
  },
];

const BOOKS = [
  { title: "Alice’s Adventures in Wonderland", author: "Lewis Carroll, 1865" },
  { title: "The Home and the World", author: "Rabindranath Tagore, English translation of 1919" },
];

export default function LandingPage() {
  return (
    <>
      <SiteHeader />
      <main>
        <div className="mx-auto grid max-w-6xl items-end gap-x-12 gap-y-6 px-4 pt-10 pb-10 sm:px-8 lg:grid-cols-[minmax(0,1fr)_21rem] lg:pt-14">
          <h1 className="font-book text-[clamp(2.75rem,7vw,5rem)] leading-[1.04] tracking-[-0.02em]">
            Read in English.
            <br />
            Ask in Kannada.
          </h1>
          <div>
            <p className="text-lg text-pretty">
              Select a passage and ask about it, by voice or by typing, in Kannada, Hindi or
              English. The answer appears in the margin.
            </p>
            <Link
              href="/library"
              className={buttonVariants({ size: "lg", className: "mt-4 h-11 px-5 text-base" })}
            >
              Start reading
            </Link>
          </div>
        </div>

        <section
          aria-label="An example from chapter one of Alice"
          className="mx-auto grid max-w-6xl lg:grid-cols-[minmax(0,1fr)_21rem] lg:gap-x-12 lg:px-8"
        >
          <div className="bg-page px-5 pt-10 pb-12 sm:px-12 lg:rounded-t-lg lg:px-16">
            <div className="book-text mx-auto max-w-[36rem]">
              <h2 className="text-[1.4em] leading-snug">Down the Rabbit-Hole</h2>
              <p>
                <span className="max-lg:hidden">
                  There was nothing so very remarkable in that; nor did Alice think it so very much
                  out of the way to hear the Rabbit say to itself, “Oh dear! Oh dear! I shall be
                  late!” (when she thought it over afterwards, it occurred to her that she ought to
                  have wondered at this, but at the time it all seemed quite natural);{" "}
                </span>
                <span className="lg:hidden">… </span>
                but when the Rabbit actually{" "}
                <mark className="mark" data-pending="true">
                  took a watch out of its waistcoat-pocket
                </mark>
                , and looked at it, and then hurried on, Alice started to her feet, for it flashed
                across her mind that she had never before seen a rabbit with either a
                waistcoat-pocket, or a watch to take out of it
                <span className="lg:hidden"> …</span>
                <span className="max-lg:hidden">
                  , and burning with curiosity, she ran across the field after it, and fortunately
                  was just in time to see it pop down a large rabbit-hole under the hedge.
                </span>
              </p>
              <p className="max-lg:hidden">
                In another moment down went Alice after it, never once considering how in the world
                she was to get out again.
              </p>
            </div>
          </div>
          <aside className="px-5 pt-8 pb-12 sm:px-12 lg:px-0 lg:pt-24">
            <p lang="kn" className="font-book text-xl">
              ಮೊಲ ತನ್ನ ಜೇಬಿನಿಂದ ಏನು ತೆಗೆಯಿತು?
            </p>
            <p className="text-ink-soft">“What did the rabbit take out of its pocket?”</p>
            <p lang="kn" className="font-book text-peacock mt-5 text-xl leading-relaxed">
              ಮೊಲ ತನ್ನ ಸೊಂಟದ ಜೇಬಿನಿಂದ ಒಂದು ಗಡಿಯಾರವನ್ನು ತೆಗೆಯಿತು. ಆ ಗಡಿಯಾರವನ್ನು ನೋಡಿ ಆಲಿಸ್ ಆಶ್ಚರ್ಯಚಕಿತಳಾದಳು.
            </p>
            <div className="mt-4">
              <SampleAudio />
            </div>
            <p className="text-ink-soft mt-4 text-[0.9375rem]">
              This is a real answer from Mitro, with its real voice.
            </p>
          </aside>
        </section>

        <section className="bg-page">
          <dl className="mx-auto grid max-w-6xl gap-x-12 gap-y-10 px-5 py-16 sm:px-8 md:grid-cols-3">
            {PROMISES.map((promise) => (
              <div key={promise.title}>
                <dt className="font-book text-2xl leading-snug">{promise.title}</dt>
                <dd className="mt-2 max-w-[38ch] text-pretty">{promise.text}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="mx-auto max-w-6xl px-5 py-16 sm:px-8">
          <h2 className="text-lg">
            Two books are ready, or import your own EPUB, PDF or text file.
          </h2>
          <ul className="mt-6 space-y-6">
            {BOOKS.map((book) => (
              <li key={book.title}>
                <p className="font-book text-[clamp(1.75rem,4.5vw,3rem)] leading-tight">
                  {book.title}
                </p>
                <p className="text-ink-soft">{book.author}</p>
              </li>
            ))}
          </ul>
          <Link
            href="/library"
            className={buttonVariants({ size: "lg", className: "mt-8 h-11 px-5 text-base" })}
          >
            Start reading
          </Link>
        </section>
      </main>
      <footer className="text-ink-soft mx-auto max-w-6xl px-5 pb-12 text-[0.9375rem] sm:px-8">
        <p className="max-w-[60ch] text-pretty">
          The book is always in dark ink and Mitro is always in blue, so you can see who is
          speaking. Mitro can be wrong. Its language and speech models come from Sarvam AI.
        </p>
      </footer>
    </>
  );
}
