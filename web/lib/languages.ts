import type { Language } from "./types";

/** All that Sarvam can chat in, hear, translate and speak. backend/mitro/languages has the same. */
export const LANGUAGES: { id: Language; name: string; own: string }[] = [
  { id: "en", name: "English", own: "English" },
  { id: "kn", name: "Kannada", own: "ಕನ್ನಡ" },
  { id: "hi", name: "Hindi", own: "हिन्दी" },
  { id: "te", name: "Telugu", own: "తెలుగు" },
  { id: "ta", name: "Tamil", own: "தமிழ்" },
  { id: "ml", name: "Malayalam", own: "മലയാളം" },
  { id: "mr", name: "Marathi", own: "मराठी" },
  { id: "bn", name: "Bengali", own: "বাংলা" },
  { id: "gu", name: "Gujarati", own: "ગુજરાતી" },
  { id: "pa", name: "Punjabi", own: "ਪੰਜਾਬੀ" },
  { id: "or", name: "Odia", own: "ଓଡ଼ିଆ" },
];

const SCRIPTS: [RegExp, Language][] = [
  [/[\u0c80-\u0cff]/, "kn"],
  [/[\u0c00-\u0c7f]/, "te"],
  [/[\u0b80-\u0bff]/, "ta"],
  [/[\u0d00-\u0d7f]/, "ml"],
  [/[\u0980-\u09ff]/, "bn"],
  [/[\u0a80-\u0aff]/, "gu"],
  [/[\u0a00-\u0a7f]/, "pa"],
  [/[\u0b00-\u0b7f]/, "or"],
  // Marathi shares its script with Hindi. These words are only Marathi.
  [/(?<!\S)(?:आहेत?|आणि|नाहीत?|काय|मला|तुम्ही|माझ[ाीे]|माझ्या|झाल[ेाी])(?=[\s,.?!]|$)/, "mr"],
  [/[\u0900-\u0963\u0966-\u097f]/, "hi"],
];

/** The language for the browser and the screen reader. Memories keep the reader's language. */
export function languageOf(text: string): Language {
  return SCRIPTS.find(([script]) => script.test(text))?.[1] ?? "en";
}
