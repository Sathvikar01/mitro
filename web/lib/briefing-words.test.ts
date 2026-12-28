import { describe, expect, it, vi } from "vitest";

import { ApiError } from "./api";
import { briefingWords, problemIn } from "./briefing-words";
import { LANGUAGES, languageOf } from "./languages";

vi.mock("./supabase", () => ({ freshToken: vi.fn(), lastToken: vi.fn() }));

const all = (id: (typeof LANGUAGES)[number]["id"]) =>
  Object.entries(briefingWords(id)).map(([name, words]) => ({
    name,
    text:
      typeof words === "function" ? (words as (...parts: string[]) => string)("12", "34") : words,
  }));

describe("the words around the briefing", () => {
  it.each(LANGUAGES.filter(({ id }) => id !== "en"))("are all in $name", ({ id }) => {
    const english = new Map(all("en").map(({ name, text }) => [name, text]));
    for (const { name, text } of all(id)) {
      if (name === "end") continue; // Only the mark at the end of a sentence.
      expect(text, name).not.toBe(english.get(name));
      // Nothing in English letters but the name of the app and of the AI.
      expect(text.replace(/Mitro|AI/g, ""), name).not.toMatch(/[a-z]/i);
      const script = languageOf(text);
      expect(id === "mr" ? ["hi", "mr"] : [id], name).toContain(script);
      for (const number of english.get(name)!.match(/\d+/g) ?? []) expect(text).toContain(number);
    }
  });

  it("tell what went wrong in the language of the briefing", () => {
    const limit = new ApiError(429, "daily_limit", "You reached today's limit.");
    expect(problemIn("en", limit)).toBe("You reached today's limit.");
    expect(problemIn("kn", limit)).toBe(briefingWords("kn").limit);
    expect(problemIn("hi", new ApiError(500, "unknown", "No."))).toBe(briefingWords("hi").failed);
    expect(problemIn("hi", new Error("No."))).toBe(briefingWords("hi").failed);
  });
});
