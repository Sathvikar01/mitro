import Link from "next/link";

import { Wordmark } from "@/components/brand";
import { Jacket } from "@/components/jacket";
import { MovingWater } from "@/components/moving-water";
import { Story } from "@/components/story";
import { ThemeChoice } from "@/components/theme-choice";
import { buttonVariants } from "@/components/ui/button";

const WIDE = "mx-auto max-w-[90rem] px-5 sm:px-8 lg:px-12";

const BOOKS = [
  {
    id: "alice",
    title: "Alice's Adventures in Wonderland",
    author: "Lewis Carroll",
    about: "1865",
  },
  {
    id: "home",
    title: "The Home and the World",
    author: "Rabindranath Tagore",
    about: "English translation of 1919",
  },
  { id: "yours", title: "Your own book", author: "EPUB, PDF or text", about: "Only you see it" },
];

export default function LandingPage() {
  return (
    <>
      <main>
        <Story />

        <section className={`${WIDE} grid gap-y-24 py-28 lg:gap-y-40 lg:py-44`}>
          <div className="reveal grid gap-8 lg:grid-cols-[7fr_5fr] lg:items-end lg:gap-16">
            <h2 className="display text-page max-w-[13ch]">It answers from your pages.</h2>
            <p className="text-lead max-w-[46ch] text-pretty">
              Mitro searches only the pages up to your place, and an answer about the book quotes
              the words it uses. If the pages do not say, it is made to tell you so.
            </p>
          </div>

          <div className="reveal grid gap-10 lg:grid-cols-[5fr_7fr] lg:items-center lg:gap-16">
            <div className="max-w-[46ch] lg:order-2 lg:justify-self-end">
              <h2 className="display text-page">It tries not to spoil the story.</h2>
              <p className="text-lead mt-6 text-pretty">
                Mitro searches no further than your place, and we check answers for names you have
                not met yet. A language model can still remember a famous book, so no check is
                perfect.
              </p>
            </div>
            {/* The pages before the ribbon are open to Mitro. The pages after it stay closed. */}
            <svg
              viewBox="0 0 480 220"
              role="img"
              aria-label="A row of pages. Mitro sees the pages before your ribbon only."
              className="w-full"
            >
              {Array.from({ length: 24 }, (_, page) => (
                <rect
                  key={page}
                  x={page * 20 + 2}
                  y={34 + Math.abs(Math.sin(page * 1.7)) * 12}
                  width="13"
                  height={150 - Math.abs(Math.sin(page * 1.7)) * 12}
                  rx="2"
                  fill={page < 10 ? "var(--aqua)" : "none"}
                  stroke={page < 10 ? "none" : "var(--field)"}
                />
              ))}
              <path d="M193 0h14v214l-7-9-7 9z" fill="var(--teal)" />
            </svg>
          </div>

          <div className="reveal grid gap-8 lg:grid-cols-[7fr_5fr] lg:items-end lg:gap-16">
            <h2 className="display text-page max-w-[14ch]">
              It keeps <mark className="mark">what you did</mark>.
            </h2>
            <p className="text-lead max-w-[46ch] text-pretty">
              Your place, highlights, notes and questions wait for you on every device. You can
              correct what Mitro remembers, and you can delete any of it.
            </p>
          </div>
        </section>

        <section className="bg-wash">
          <div className={`${WIDE} grid gap-14 py-24 lg:grid-cols-[4fr_8fr] lg:gap-20 lg:py-36`}>
            <div>
              <h2 className="display text-page">Two books are ready. Or bring yours.</h2>
              <Link href="/today" className={buttonVariants({ size: "lg", className: "mt-10" })}>
                Start reading
              </Link>
            </div>
            <ul className="grid grid-cols-2 gap-x-6 gap-y-10 sm:grid-cols-3 sm:gap-x-10">
              {BOOKS.map((book) => (
                <li key={book.id} className="reveal max-sm:last:hidden">
                  <Link href="/library" className="opens block rounded-sm">
                    <Jacket
                      book={{ ...book, furthest_seq: null, passage_count: 1 }}
                      moves={false}
                    />
                    <span className="font-book mt-5 block text-xl leading-snug">{book.title}</span>
                    <span className="text-soft text-small">
                      {book.author}, {book.about}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        </section>
      </main>
      <footer
        className={`${WIDE} flex flex-col gap-12 py-16 md:flex-row md:items-end md:justify-between`}
      >
        <div>
          <Wordmark />
          <p className="text-soft text-small mt-6 max-w-[52ch] text-pretty">
            Mitro can be wrong, so each answer shows the words it comes from. Its language and
            speech models come from Sarvam AI.
          </p>
        </div>
        <div className="w-full max-w-xs">
          <ThemeChoice />
          <MovingWater />
        </div>
      </footer>
    </>
  );
}
