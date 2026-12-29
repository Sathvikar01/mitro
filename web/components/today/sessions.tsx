"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { useSWRConfig } from "swr";

import { Refusal } from "@/components/ui/refusal";
import { send } from "@/lib/api";
import { minutesText, placeIn, todayPath } from "@/lib/today";
import type { Reply, Today } from "@/lib/types";
import { useWords } from "@/lib/words";
import { TODAY } from "@/lib/words/pages";

const MINUTES = [5, 10, 15];

/** One tap plans a stop that fits in the time, and opens the book. The page marks the stop. */
export function Sessions({ bookId }: { bookId: string }) {
  const { t, lang } = useWords(TODAY);
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const [chosen, setChosen] = useState<number | null>(null);
  const [problem, setProblem] = useState<unknown>(null);
  const busy = useRef(false);

  async function start(minutes: number) {
    if (busy.current) return;
    busy.current = true;
    setChosen(minutes);
    setProblem(null);
    try {
      const reply = await send<Reply>("POST", "/companion/replies", {
        // The server reads a time in these words. They are an order, so it does not keep them.
        body: {
          text: `I have ${minutes} minutes`,
          book_id: bookId,
          input_mode: "text",
          idempotency_key: crypto.randomUUID(),
        },
      });
      // The book opens with the new stop, also right after this page has loaded the old one.
      if (reply.kind === "plan")
        await mutate<Today>(todayPath(bookId), (now) => now && { ...now, plan: reply.plan }, {
          revalidate: false,
        });
      router.push(placeIn(bookId));
    } catch (error) {
      setProblem(error);
      setChosen(null);
    }
    busy.current = false;
  }

  return (
    <div lang={lang} role="group" aria-labelledby="how-long">
      <p id="how-long" className="text-small">
        {t.howLong}
      </p>
      <div className="mt-1.5 flex flex-wrap gap-2">
        {MINUTES.map((minutes) => (
          <button
            key={minutes}
            type="button"
            aria-busy={chosen === minutes}
            aria-disabled={chosen !== null}
            onClick={() => void start(minutes)}
            className="min-h-11 rounded-full border border-current/35 px-4 transition-colors hover:bg-current/10 aria-disabled:opacity-60"
          >
            {minutesText(minutes, lang)}
          </button>
        ))}
      </div>
      <Refusal error={problem} className="dry bg-leaf mt-3 rounded-lg px-4 py-2" />
    </div>
  );
}
