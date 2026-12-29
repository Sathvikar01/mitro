import { Jacket } from "@/components/jacket";

export const ALICE = {
  id: "alice",
  title: "Alice’s Adventures in Wonderland",
  author: "Lewis Carroll",
  furthest_seq: null,
  passage_count: 1,
};
export const HOME = {
  id: "home",
  title: "The Home and the World",
  author: "Rabindranath Tagore",
  furthest_seq: null,
  passage_count: 1,
};

// Both pages hide the two covers on a phone. There the preload takes the smallest picture.
const SIZES = "(min-width: 48rem) 12rem, 1px";

/** The two titles every reader starts with. */
export function SampleBooks() {
  return (
    <div className="floats relative mx-auto aspect-[4/3] w-full max-w-[26rem]" aria-hidden>
      <div className="absolute top-[5%] right-[12%] w-[42%] rotate-12">
        <Jacket book={HOME} moves={false} preload sizes={SIZES} />
      </div>
      <div className="absolute top-[10%] left-[11%] w-[44%] -rotate-[9deg]">
        <Jacket book={ALICE} moves={false} preload sizes={SIZES} />
      </div>
    </div>
  );
}
