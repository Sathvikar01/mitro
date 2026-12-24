import Link from "next/link";

import { SampleAudio } from "@/components/sample-audio";
import { SiteHeader } from "@/components/site-header";
import { buttonVariants } from "@/components/ui/button";

const PROMISES = [
  {
    title: "It answers from your pages",
    text: "Serene looks only at the book up to your place. Each answer shows the words that support it. If the pages do not say, it tells you so.",
  },
  {
    title: "It tries not to spoil the story",
    text: "Answers stop at the last page you read, and we check them for names you have not met yet. A language model can still remember a famous book, so no check is perfect.",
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
                <mark className="mark" data-pending="true">
                  Alice was beginning to get very tired of sitting by her sister on the bank, and of
                  having nothing to do
                </mark>
                : once or twice she had peeped into the book her sister was reading, but it had no
                pictures or conversations in it, “and what is the use of a book,” thought Alice
                “without pictures or conversations?”
              </p>
              <p className="max-lg:hidden">
                So she was considering in her own mind (as well as she could, for the hot day made
                her feel very sleepy and stupid), whether the pleasure of making a daisy-chain would
                be worth the trouble of getting up and picking the daisies, when suddenly a White
                Rabbit with pink eyes ran close by her.
              </p>
            </div>
          </div>
          <aside className="px-5 pt-8 pb-12 sm:px-12 lg:px-0 lg:pt-24">
            <p lang="kn" className="font-book text-xl">
              ಆಲಿಸ್‌ಗೆ ಏಕೆ ಬೇಸರವಾಗಿತ್ತು?
            </p>
            <p className="text-ink-soft">“Why was Alice bored?”</p>
            <p lang="kn" className="font-book text-peacock mt-5 text-xl leading-relaxed">
              ಆಲಿಸ್‌ಗೆ ತನ್ನ ತಂಗಿಯ ಪಕ್ಕದಲ್ಲಿ ಕುಳಿತು ಏನೂ ಕೆಲಸವಿಲ್ಲದೆ ಇರುವುದರಿಂದ ತುಂಬಾ ಬೇಸರವಾಗಿತ್ತು.
            </p>
            <div className="mt-4">
              <SampleAudio />
            </div>
            <p className="text-ink-soft mt-4 text-[0.9375rem]">
              This is a real answer from Serene, with its real voice.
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
          The book is always in dark ink and Serene is always in blue, so you can see who is
          speaking. Serene can be wrong. Its language and speech models come from Sarvam AI.
        </p>
      </footer>
    </>
  );
}
