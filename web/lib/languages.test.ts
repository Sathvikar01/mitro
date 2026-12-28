import { expect, it } from "vitest";

import { LANGUAGES, languageOf } from "./languages";

it("finds the language of a text by its script", () => {
  for (const { id, own } of LANGUAGES) {
    // The name "मराठी" is written the same in Hindi.
    if (id !== "mr") expect([own, languageOf(own)]).toEqual([own, id]);
  }
  expect(["ಚಿಕ್ಕ ಉತ್ತರ", "छोटा उत्तर", "Short answers"].map(languageOf)).toEqual(["kn", "hi", "en"]);
});

it("tells Marathi from Hindi by its words", () => {
  expect(languageOf("ही गोष्ट मला आवडली")).toBe("mr");
  expect(languageOf("फाटकाजवळ काय झाले?")).toBe("mr");
  expect(languageOf("मुझे यह कहानी पसंद है")).toBe("hi");
});
