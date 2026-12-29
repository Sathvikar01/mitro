"use client";

import useSWR from "swr";

import { useAccount } from "./account";
import type { Language, Profile } from "./types";

// The words of the interface, in the language of the answers. Each part of the app has its own table
// in `lib/words/`. A word without a translation stays in English, so a table can grow.
type Source<K extends string> = { en: Record<K, string> } & Partial<Record<Language, object>>;

/** English gives the names of the words, and the other languages can only use those. */
export const table = <const T extends Record<string, string>>(
  words: { en: T } & Partial<
    Record<Exclude<Language, "en">, Partial<Record<keyof T & string, string>>>
  >,
) => words as Source<keyof T & string>;

type Words = Record<string, string>;

/** The words of one language. `lang` tells the browser which script to expect. */
export function wordsIn<K extends string>(
  words: Source<K>,
  language: Language,
): { t: Record<K, string>; lang: Language } {
  const own = words[language] as Words | undefined;
  return own ? { t: { ...words.en, ...own }, lang: language } : { t: words.en, lang: "en" };
}

/** Puts values in the places of a sentence: `fill("Next: {title}", { title })`. */
export const fill = (sentence: string, values: Record<string, string | number>) =>
  sentence.replace(/\{(\w+)\}/g, (place, name: string) => String(values[name] ?? place));

const KEY = "mitro:language";

/** A visitor picks a language before there is an account. The first session starts with it. */
export function rememberLanguage(language: Language) {
  try {
    localStorage.setItem(KEY, language);
  } catch {
    // A browser can refuse to store. The choice then lasts for this page only.
  }
}

export function rememberedLanguage(): Language | null {
  try {
    return localStorage.getItem(KEY) as Language | null;
  } catch {
    return null;
  }
}

export function useWords<K extends string>(words: Source<K>) {
  const signedIn = useAccount().status === "in";
  const { data: me } = useSWR<Profile>(signedIn ? "/me" : null);
  return wordsIn(words, me?.answer_language ?? "en");
}
