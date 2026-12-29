import { expect, it, vi } from "vitest";

import { HABITS, HISTORY, JOURNAL, LIBRARY, SETTINGS, SHARED, TODAY } from "./pages";
import { READER } from "./reader";

vi.mock("../supabase", () => ({ supabase: {} }));

const places = (sentence: string) => (sentence.match(/\{\w+\}/g) ?? []).sort();

it.each(Object.entries({ HABITS, HISTORY, JOURNAL, LIBRARY, READER, SETTINGS, SHARED, TODAY }))(
  "%s has each word in the 11 languages, with the same values in it",
  (_, words) => {
    expect(Object.keys(words)).toHaveLength(11);
    for (const [language, own] of Object.entries(words))
      for (const [name, english] of Object.entries(words.en)) {
        const said = (own as Record<string, string>)[name] ?? "";
        expect(said, `${language} ${name}`).not.toBe("");
        expect(places(said), `${language} ${name}`).toEqual(places(english));
      }
  },
);
