// @vitest-environment jsdom
import { describe, expect, it } from "vitest";

import {
  type Mark,
  apostrophes,
  firstSentence,
  isFewWords,
  nameIn,
  pickedText,
  rangeOf,
  segments,
  sharing,
  trimmed,
  wholeWords,
  wordsAt,
} from "./text";
import type { Passage } from "./types";

const mark = (id: string, start: number, end: number) => ({ id, start, end, note: false });

describe("segments", () => {
  it("keeps the exact text and marks the right part", () => {
    const parts = segments("a White Rabbit ran", [mark("h", 2, 14)]);
    expect(parts.map((p) => p.text).join("")).toBe("a White Rabbit ran");
    expect(parts.find((p) => p.mark)?.text).toBe("White Rabbit");
  });

  it("shows the shorter of two overlapping marks", () => {
    const parts = segments("abcdef", [mark("long", 0, 6), mark("short", 2, 4)]);
    expect(parts.map((p) => [p.text, p.mark?.id])).toEqual([
      ["ab", "long"],
      ["cd", "short"],
      ["ef", "long"],
    ]);
  });

  it("ignores marks outside the text", () => {
    expect(segments("abc", [mark("old", 5, 9)])).toEqual([{ text: "abc", mark: null }]);
  });
});

describe("sharing", () => {
  const at = (id: string, start: number, end: number): Mark => ({ id, start, end, note: true });
  const ids = (marks: Mark[], one: Mark) => sharing(marks, one).map((m) => m.id);

  it("finds both notes on the same words", () => {
    const marks = [at("b", 2, 6), at("a", 2, 6)];
    expect(ids(marks, marks[0])).toEqual(["a", "b"]);
    expect(ids(marks, marks[1])).toEqual(["a", "b"]);
  });

  it("finds a long mark that has no words of its own", () => {
    const [long, left, right] = [at("long", 0, 10), at("left", 0, 5), at("right", 5, 10)];
    const marks = [left, right, long];
    expect(segments("0123456789", marks).map((s) => s.mark?.id)).toEqual(["left", "right"]);
    expect(ids(marks, left)).toEqual(["long", "left"]);
    expect(ids(marks, right)).toEqual(["long", "right"]);
    expect(ids(marks, long)).toEqual(["long", "left", "right"]);
  });

  it("finds a part that two marks share, and leaves out a neighbour and a question", () => {
    const [first, second, next] = [at("first", 0, 5), at("second", 3, 8), at("next", 8, 9)];
    const question = { ...at("question", 0, 9), pending: true };
    expect(ids([first, second, next, question], first)).toEqual(["first", "second"]);
    expect(ids([first, second, next, question], next)).toEqual(["next"]);
  });
});

it("trims blanks from both ends", () => {
  expect(trimmed("  tea ", 0, 6)).toEqual([2, 5]);
  expect(trimmed("   ", 0, 3)).toBeNull();
});

describe.each([
  ["the word splitter of the browser", undefined],
  ["the letters alone, for an old browser", null],
])("wholeWords with %s", (_, words) => {
  const snap = (content: string, part: string, from = 0) => {
    const start = content.indexOf(part, from);
    return content.slice(...wholeWords(content, start, start + part.length, words));
  };

  it("completes a word that the selection cuts", () => {
    expect(snap("a pair of white kid gloves in one hand", "id gl")).toBe("kid gloves");
    expect(snap("a pair of white kid gloves", "l")).toBe("gloves");
  });
  it("keeps exact words, and the punctuation that the reader took or left", () => {
    expect(snap("“Oh dear! I shall be late!” said he", "Oh dear")).toBe("Oh dear");
    expect(snap("“Oh dear! I shall be late!” said he", "“Oh dear!")).toBe("“Oh dear!");
    expect(snap("“Oh dear! I shall be late!” said he", "!")).toBe("!");
    expect(snap("all dark--overhead was", "over")).toBe("overhead");
  });
  it("keeps the parts of a word together", () => {
    expect(snap("Alice’s sister", "Ali")).toBe("Alice’s");
    expect(snap("she didn't go", "did")).toBe("didn't");
    expect(snap("down the rabbit-hole they went", "ho")).toBe("rabbit-hole");
    expect(snap("a will-o'-the-wisp there", "-the")).toMatch(/-the-wisp$/);
    expect(snap("a tick-tack-toe game", "-tack")).toBe("tick-tack-toe");
  });
  it("knows the letters of India", () => {
    expect(snap("ಆಲಿಸ್ ತನ್ನ ಅಕ್ಕನ ಪಕ್ಕದಲ್ಲಿ ಕುಳಿತಿದ್ದಳು", "ಕ್ಕದ")).toBe("ಪಕ್ಕದಲ್ಲಿ");
    expect(snap("वह किताब पढ़ रही थी।", "ता")).toBe("किताब");
    expect(snap("वह किताब पढ़ रही थी।", "थ")).toBe("थी");
  });
});

it("leaves the lines of old italics out of the word", () => {
  expect("nothing so _very_ odd".slice(...wholeWords("nothing so _very_ odd", 13, 14))).toBe(
    "very",
  );
});

describe("firstSentence", () => {
  const text = (content: string, kind: Passage["kind"] = "text", seq = 1): Passage => ({
    id: `p${seq}`,
    seq,
    stable_key: `p${seq}`,
    kind,
    content,
    source_location: {},
  });
  const words = (passages: Passage[], from = 1) => {
    const found = firstSentence(passages, from);
    return found && passages.find((p) => p.id === found.id)!.content.slice(found.start, found.end);
  };

  it("takes the first full sentence after the heading", () => {
    const line = "It is a truth universally acknowledged, that he is in want of a wife.";
    expect(words([text("CHAPTER I", "heading"), text(`${line} However little.`, "text", 2)])).toBe(
      line,
    );
  });
  it("adds to a very short one", () => {
    expect(
      words([text("Call me Ishmael. Some years ago I had little money in my purse. So.")]),
    ).toBe("Call me Ishmael. Some years ago I had little money in my purse.");
  });
  it("stops at a pause in a very long one", () => {
    const thought = "Alice was beginning to get very tired of having nothing to do";
    expect(
      words([text(`${thought}: once or twice she had peeped ${"and looked ".repeat(20)}`)]),
    ).toBe(thought);
  });
  it("starts at the place of the reader, and can find nothing", () => {
    const one = text("This is the first one, and it is long enough.");
    const two = text("This is the second one, and it is long enough.", "text", 2);
    expect(words([one, two], 2)).toBe(two.content);
    expect(words([one, two], 3)).toBeNull();
  });
});

describe("wordsAt", () => {
  const passages = (["heading", "heading", "text", "heading", "break", "verse"] as const).map(
    (kind, index): Passage => ({
      id: `p${index}`,
      seq: index + 1,
      stable_key: `p${index}`,
      kind,
      content: `${kind} ${index}`,
      source_location: {},
    }),
  );

  it("gives the passage at the place", () => {
    expect(wordsAt(passages, "p2")).toBe("text 2");
  });
  it("gives the text after a heading, also in the middle of a chapter", () => {
    expect(wordsAt(passages, "p0")).toBe("text 2");
    expect(wordsAt(passages, "p3")).toBe("verse 5");
  });
  it("gives nothing for a place in another chapter", () => {
    expect(wordsAt(passages, "elsewhere")).toBeUndefined();
    expect(wordsAt(passages, null)).toBeUndefined();
  });
});

describe("pickedText", () => {
  const passage = (id: string, content: string, kind: Passage["kind"] = "text"): Passage => ({
    id,
    seq: 1,
    stable_key: id,
    kind,
    content,
    source_location: {},
  });
  const page = (html: string) => {
    const root = document.createElement("div");
    root.innerHTML = html;
    document.body.replaceChildren(root);
    return root;
  };
  const range = (start: [Node, number], end: [Node, number]) => {
    const picked = document.createRange();
    picked.setStart(...start);
    picked.setEnd(...end);
    return picked;
  };

  it("counts UTF-16 units across marks, as the server does", () => {
    const text = "Tea 🫖 for the Hatter";
    const root = page(`<p data-passage="a">Tea <mark>🫖 for</mark> the Hatter</p>`);
    const last = root.querySelector("p")!.lastChild!;
    const picked = pickedText(range([last, 5], [last, 11]), root, [passage("a", text)]);
    const [found] = picked!.selections;
    expect(text.slice(found.start_offset, found.end_offset)).toBe("Hatter");
    expect(picked!.quote).toBe("Hatter");
  });

  it("splits a selection over two passages and skips the break between them", () => {
    const root = page(
      `<p data-passage="a">First one.</p><p data-passage="x">***</p><p data-passage="b">Second one.</p>`,
    );
    const [a, , b] = root.children;
    const picked = pickedText(range([a.firstChild!, 6], [b.firstChild!, 6]), root, [
      passage("a", "First one."),
      passage("x", "***", "break"),
      passage("b", "Second one."),
    ]);
    expect(picked).toEqual({
      quote: "one.\nSecond",
      selections: [
        { passage_id: "a", start_offset: 6, end_offset: 10 },
        { passage_id: "b", start_offset: 0, end_offset: 6 },
      ],
    });
  });

  it("sends full words when the selection cuts them, also over two passages", () => {
    const root = page(
      `<p data-passage="a">White <mark>glo</mark>ves.</p><p data-passage="b">ಪುಸ್ತಕ ಓದಿ</p>`,
    );
    const [a, b] = root.children;
    const picked = pickedText(range([a.lastChild!, 1], [b.firstChild!, 2]), root, [
      passage("a", "White gloves."),
      passage("b", "ಪುಸ್ತಕ ಓದಿ"),
    ]);
    expect(picked).toEqual({
      quote: "gloves.\nಪುಸ್ತಕ",
      selections: [
        { passage_id: "a", start_offset: 6, end_offset: 13 },
        { passage_id: "b", start_offset: 0, end_offset: "ಪುಸ್ತಕ".length },
      ],
    });
  });

  it("finds the place of letters again, across marks", () => {
    const root = page(`<p data-passage="a">White <mark>glo</mark>ves.</p>`);
    const found = rangeOf(root.querySelector("p")!, 6, 12);
    expect(found.toString()).toBe("gloves");
    expect(pickedText(found, root, [passage("a", "White gloves.")])!.quote).toBe("gloves");
  });

  it("refuses a selection that is larger than the server accepts", () => {
    const ids = ["1", "2", "3", "4", "5", "6", "7"];
    const root = page(ids.map((id) => `<p data-passage="${id}">text</p>`).join(""));
    const all = range([root.firstChild!.firstChild!, 0], [root.lastChild!.firstChild!, 4]);
    expect(
      pickedText(
        all,
        root,
        ids.map((id) => passage(id, "text")),
      ),
    ).toBeNull();
  });
});

describe("apostrophes", () => {
  it("prints the mark of a typewriter as a book does, only inside a word", () => {
    expect(apostrophes("Alice's Adventures")).toBe("Alice’s Adventures");
    expect(apostrophes("'Tis the L'Étranger of ’26")).toBe("'Tis the L’Étranger of ’26");
  });
});

describe("the words of the small card", () => {
  const content = "Alice sat down. She told Mrs. Rachel of the River Gate, and I met Alice again.";
  const text = { id: "a", seq: 1, kind: "text", content } as Passage;
  const pick = (quote: string) => {
    const start_offset = content.indexOf(quote);
    const place = { passage_id: "a", start_offset, end_offset: start_offset + quote.length };
    return { quote, selections: [place] };
  };

  it("takes one to three words of one passage", () => {
    expect(isFewWords(pick("sat"))).toBe(true);
    expect(isFewWords(pick("the River Gate"))).toBe(true);
    expect(isFewWords(pick("of the River Gate"))).toBe(false);
    const { selections } = pick("sat");
    expect(isFewWords({ quote: "sat", selections: [...selections, ...selections] })).toBe(false);
  });

  it("finds a name, and not the first word of a sentence", () => {
    expect(nameIn(pick("Alice"), [text])).toBe("Alice");
    expect(nameIn({ ...pick("Alice"), quote: "Alice’s" }, [text])).toBe("Alice");
    expect(nameIn(pick("Mrs. Rachel"), [text])).toBe("Mrs. Rachel");
    expect(nameIn(pick("River Gate"), [text])).toBe("River Gate");
    for (const other of ["She", "I", "told", "Mrs. Rachel of"])
      expect(nameIn(pick(other), [text]), other).toBeNull();
  });
});
