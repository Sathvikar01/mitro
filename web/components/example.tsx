"use client";

import { Tabs } from "@base-ui/react/tabs";
import localFont from "next/font/local";
import { useRef } from "react";

import { Logo } from "@/components/brand";
import { VoicePlayer } from "@/components/voice/player";
import { LANGUAGES } from "@/lib/languages";
import type { Language } from "@/lib/types";
import { rememberLanguage } from "@/lib/words";

/** Only the letters of the ten names, from the Anek fonts (OFL). The full fonts have 700 KB. */
const names = localFont({ src: "./language-names.woff2", weight: "500" });

/**
 * One question about the marked line, in each language. The answers come from Mitro: its prompt, its
 * checks and its model. The voices in public/voices are its voices, and each one says its answer.
 */
const ASKED: Record<Exclude<Language, "en">, { question: string; answer: string }> = {
  kn: {
    question: "ಮೊಲ ತನ್ನ ಜೇಬಿನಿಂದ ಏನು ತೆಗೆಯಿತು?",
    answer: "ಮೊಲ ತನ್ನ ಸೊಂಟದ ಜೇಬಿನಿಂದ ಒಂದು ಗಡಿಯಾರವನ್ನು ತೆಗೆಯಿತು. ಆ ಗಡಿಯಾರವನ್ನು ನೋಡಿ ಆಲಿಸ್ ಆಶ್ಚರ್ಯಚಕಿತಳಾದಳು.",
  },
  hi: {
    question: "खरगोश ने अपनी जेब से क्या निकाला?",
    answer:
      "खरगोश ने अपनी वास्कट की जेब से एक घड़ी निकाली। एलिस ने पहले कभी किसी खरगोश को वास्कट की जेब या घड़ी के साथ नहीं देखा था।",
  },
  te: {
    question: "కుందేలు తన జేబులో నుండి ఏమి తీసింది?",
    answer: "కుందేలు తన జేబులో నుండి ఒక గడియారాన్ని తీసింది. ఆ గడియారాన్ని చూసి ఆలిస్ చాలా ఆశ్చర్యపోయింది.",
  },
  ta: {
    question: "முயல் தன் பையிலிருந்து எதை எடுத்தது?",
    answer: "முயல் தன் வாஸ்ட்கோட் பையிலிருந்து கடிகாரத்தை எடுத்தது.",
  },
  ml: {
    question: "മുയൽ പോക്കറ്റിൽ നിന്ന് എന്താണ് പുറത്തെടുത്തത്?",
    answer:
      "മുയൽ അതിന്റെ വാസ്‌കോട്ട് പോക്കറ്റിൽ നിന്ന് ഒരു വാച്ച് പുറത്തെടുത്തു. അത് നോക്കിയ ശേഷം അത് വേഗം മുന്നോട്ട് പോയി.",
  },
  mr: {
    question: "सशाने आपल्या खिशातून काय काढले?",
    answer: "सशाने आपल्या वेस्टकोटच्या खिशातून घड्याळ काढले.",
  },
  bn: {
    question: "খরগোশটা তার পকেট থেকে কী বের করল?",
    answer:
      "খরগোশটি তার পকেট থেকে একটি ঘড়ি বের করেছিল। অ্যালিস অবাক হয়েছিল কারণ সে আগে কখনও পকেট বা ঘড়িওয়ালা খরগোশ দেখেনি।",
  },
  gu: {
    question: "સસલાએ પોતાના ખિસ્સામાંથી શું કાઢ્યું?",
    answer:
      "સસલાએ પોતાના ખિસ્સામાંથી ઘડિયાળ કાઢી અને તેમાં જોયું. આ જોઈને એલિસને ખૂબ જ ઉત્સુકતા થઈ અને તે તેની પાછળ દોડી.",
  },
  pa: {
    question: "ਖ਼ਰਗੋਸ਼ ਨੇ ਆਪਣੀ ਜੇਬ ਵਿੱਚੋਂ ਕੀ ਕੱਢਿਆ?",
    answer: "ਖਰਗੋਸ਼ ਨੇ ਆਪਣੀ ਜੇਬ ਵਿੱਚੋਂ ਇੱਕ ਘੜੀ ਕੱਢੀ।",
  },
  or: {
    question: "ଠେକୁଆ ନିଜ ପକେଟରୁ କ’ଣ ବାହାର କଲା?",
    answer: "ଠେକୁଆ ନିଜ ପକେଟରୁ ଘଣ୍ଟା ବାହାର କଲା।",
  },
};

async function voice(language: Language) {
  const response = await fetch(`/voices/${language}.mp3`);
  if (!response.ok) throw new Error("The sound did not load.");
  return response.blob();
}

/** A real exchange about the highlighted passage. Switching tabs stops the previous voice. */
export function Example() {
  const sample = useRef<HTMLDivElement>(null);
  return (
    <Tabs.Root
      ref={sample}
      defaultValue="kn"
      // The setup starts with the language that the visitor looked at here.
      onValueChange={(language) => rememberLanguage(language as Language)}
      className="scroll-my-4"
    >
      <Tabs.List
        aria-label="Language of the question"
        className={`${names.className} mx-1 grid grid-cols-5 gap-1 sm:mx-4 lg:grid-cols-10`}
      >
        {LANGUAGES.map(
          ({ id, own, name }) =>
            id !== "en" && (
              <Tabs.Tab
                key={id}
                value={id}
                lang={id}
                title={name}
                onClick={() => sample.current?.scrollIntoView({ block: "nearest" })}
                className="index-tab min-h-11 min-w-0 cursor-pointer rounded-t-lg text-base leading-none max-lg:rounded-lg max-[24rem]:text-sm lg:min-h-12 lg:text-lg"
              >
                {own}
              </Tabs.Tab>
            ),
        )}
      </Tabs.List>
      <figure
        aria-label="A page of a book, with a question about it and the answer in the margin"
        className="dry bg-leaf text-ink divide-rule grid divide-y rounded-xl shadow-(--lift) max-lg:mt-2 lg:grid-cols-[1.15fr_1fr] lg:divide-x lg:divide-y-0"
      >
        <div className="p-5 sm:px-8 sm:py-7">
          <p className="text-soft text-small">Alice’s Adventures in Wonderland, chapter 1</p>
          <h2 className="font-book text-title mt-2 font-medium">Down the Rabbit-Hole</h2>
          <blockquote
            lang="en"
            className="font-book mt-5 text-xl leading-relaxed text-pretty lg:text-[1.375rem]"
          >
            …but when the Rabbit actually{" "}
            <mark className="mark drawn">took a watch out of its waistcoat-pocket</mark>, and looked
            at it, and then hurried on, Alice started to her feet
            <span className="max-lg:hidden">
              , for it flashed across her mind that she had never before seen a rabbit with either a
              waistcoat-pocket, or a watch to take out of it
            </span>
            …
          </blockquote>
        </div>
        <figcaption className="min-w-0 p-5 sm:px-8 sm:py-7">
          {LANGUAGES.map(({ id, name }) => {
            if (id === "en") return null;
            const { question, answer } = ASKED[id];
            return (
              <Tabs.Panel key={id} value={id} className="rounded-md">
                <p lang={id} className="text-lead font-medium">
                  {question}
                </p>
                <p className="text-soft text-small mt-1">
                  “What did the rabbit take out of its pocket?”
                </p>
                <div className="text-voice text-small mt-4 flex items-center gap-2 font-medium">
                  <Logo className="h-4" /> Mitro
                </div>
                <p lang={id} className="font-book text-voice mt-2 text-lg leading-relaxed">
                  {answer}
                </p>
                <VoicePlayer load={() => voice(id)} name={`Listen in ${name}`} className="mt-2" />
              </Tabs.Panel>
            );
          })}
        </figcaption>
      </figure>
      <p className="text-small mt-4 sm:px-4">
        Real answers from Mitro, in its own voice. English works too, as the eleventh language.
      </p>
    </Tabs.Root>
  );
}
