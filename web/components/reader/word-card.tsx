"use client";

import { type CSSProperties, type RefObject, useEffect } from "react";
import useSWR from "swr";

import { CloseIcon, PlayIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Refusal } from "@/components/ui/refusal";
import { send } from "@/lib/api";
import type { PickedText, Profile, WordMeaning } from "@/lib/types";
import { useWords } from "@/lib/words";
import { READER } from "@/lib/words/reader";

/** The voice of the browser says the English word. It costs nothing, and some browsers have none. */
const canSpeak = () => typeof window !== "undefined" && "speechSynthesis" in window;

function say(word: string) {
  const spoken = new SpeechSynthesisUtterance(word);
  spoken.lang = "en-IN";
  spoken.rate = 0.85;
  speechSynthesis.cancel();
  speechSynthesis.speak(spoken);
}

/**
 * The meaning of one to three words, on the page. It covers a few lines at most, so the reader reads
 * on without a panel. The first tap pays for it, and the same word again is free on this visit.
 */
export function WordCard({
  card,
  bookId,
  picked,
  floats,
  style,
  onMore,
  onClose,
}: {
  card: RefObject<HTMLDivElement | null>;
  bookId: string;
  picked: PickedText;
  floats: boolean;
  style: CSSProperties | undefined;
  onMore: () => void;
  onClose: () => void;
}) {
  const { t, lang } = useWords(READER);
  const { data: me } = useSWR<Profile>("/me");
  const [place] = picked.selections;
  const { data, error, isValidating, mutate } = useSWR(
    me ? ["word", bookId, place, me.answer_language] : null,
    ([, book, selection, language]) =>
      send<WordMeaning>("POST", `/books/${book}/words`, { body: { ...selection, language } }),
    {
      revalidateIfStale: false,
      revalidateOnFocus: false,
      revalidateOnReconnect: false,
      shouldRetryOnError: false,
    },
  );
  useEffect(() => {
    card.current?.focus({ preventScroll: true });
    return () => {
      if (canSpeak()) speechSynthesis.cancel();
    };
  }, [card]);

  return (
    <section
      ref={card}
      tabIndex={-1}
      lang={lang}
      aria-label={t.wordMeaning}
      style={style}
      className={`bar bg-leaf text-ink border-rule z-40 border shadow-(--lift) outline-none ${
        floats
          ? "absolute w-72 rounded-xl p-4"
          : "fixed inset-x-0 bottom-0 rounded-t-xl px-5 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]"
      }`}
    >
      <div className="flex items-center gap-1">
        <p lang="en" className="font-book text-lead min-w-0 flex-1 break-words">
          {picked.quote}
        </p>
        {canSpeak() && (
          <Button
            variant="ghost"
            size="icon"
            aria-label={t.hearWord}
            title={t.hearWord}
            onClick={() => say(picked.quote)}
          >
            <PlayIcon />
          </Button>
        )}
        <Button
          variant="ghost"
          size="icon"
          aria-label={t.close}
          className="-mr-2"
          onClick={onClose}
        >
          <CloseIcon />
        </Button>
      </div>
      <div aria-live="polite" className="min-h-14">
        {data ? (
          <div lang={data.language}>
            <p className="text-voice text-lead font-medium break-words">{data.word}</p>
            <p className="mt-0.5 text-pretty">{data.meaning}</p>
          </div>
        ) : error && !isValidating ? (
          <Refusal error={error} />
        ) : (
          <p className="text-soft">{t.findingMeaning}</p>
        )}
      </div>
      <div className="mt-1 flex gap-4">
        {error && !data && !isValidating && (
          <button
            type="button"
            className="link min-h-11"
            onClick={() => {
              card.current?.focus({ preventScroll: true }); // This button goes away.
              void mutate();
            }}
          >
            {t.again}
          </button>
        )}
        <button type="button" className="link min-h-11" onClick={onMore}>
          {t.explainMore}
        </button>
      </div>
    </section>
  );
}
