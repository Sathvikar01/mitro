// Reads the two public-domain demo books into the shape that the API returns, so that the mocked
// provider shows real pages. It needs no package: an EPUB is a zip, and Node has inflate.
import { readFileSync } from "node:fs";
import path from "node:path";
import { inflateRawSync } from "node:zlib";

const folder = path.resolve(import.meta.dirname, "../../../demo-books");

function unzip(file) {
  const zip = readFileSync(file);
  const files = new Map();
  let end = zip.length - 22;
  while (zip.readUInt32LE(end) !== 0x06054b50) end--;
  let at = zip.readUInt32LE(end + 16);
  for (let left = zip.readUInt16LE(end + 10); left > 0; left--) {
    const [method, size] = [zip.readUInt16LE(at + 10), zip.readUInt32LE(at + 20)];
    const [name, extra, comment] = [28, 30, 32].map((offset) => zip.readUInt16LE(at + offset));
    const local = zip.readUInt32LE(at + 42);
    const start = local + 30 + zip.readUInt16LE(local + 26) + zip.readUInt16LE(local + 28);
    const data = zip.subarray(start, start + size);
    files.set(zip.toString("utf8", at + 46, at + 46 + name), method ? inflateRawSync(data) : data);
    at += 46 + name + extra + comment;
  }
  return files;
}

const ENTITIES = { amp: "&", lt: "<", gt: ">", quot: '"', nbsp: " ", mdash: "—", ndash: "–" };
const plain = (html) =>
  html
    .replace(/\s*\n\s*/g, " ")
    .replace(/<br\s*\/?>/g, "\n")
    .replace(/<[^>]+>/g, "")
    .replace(/&#(x?)([\da-f]+);/gi, (_, hex, code) =>
      String.fromCodePoint(parseInt(code, hex ? 16 : 10)),
    )
    .replace(/&(\w+);/g, (all, name) => ENTITIES[name] ?? all)
    .replace(/[ \t\r]*\n[ \t\r]*/g, "\n")
    .trim();

function alice() {
  const chapters = [];
  const files = unzip(path.join(folder, "alices-adventures-in-wonderland.epub"));
  const pages = [...files]
    .filter(([name]) => /\.x?html?$/.test(name))
    .sort(([a], [b]) => a.localeCompare(b, "en", { numeric: true }));
  for (const [, data] of pages) {
    for (const [, tag, inner] of data
      .toString("utf8")
      .matchAll(/<(h[1-3]|p)\b[^>]*>([\s\S]*?)<\/\1>/g)) {
      const text = tag === "p" ? plain(inner) : plain(inner).replace(/\s+/g, " ");
      if (!text) continue;
      const heading = /^CHAPTER [IVXL]+\.?\s*(.*)$/i.exec(text);
      if (tag !== "p" && heading) chapters.push({ title: heading[1] || text, text: [text] });
      else if (tag !== "p" && /THE END|Contents|Gutenberg/i.test(text)) continue;
      else if (chapters.length && !/Gutenberg/i.test(text)) chapters.at(-1).text.push(text);
    }
  }
  return chapters;
}

function home() {
  const text = readFileSync(path.join(folder, "the-home-and-the-world.txt"), "utf8");
  const chapters = [];
  for (const block of text.split(/\r?\n\s*\r?\n/)) {
    const words = block.replace(/\s+/g, " ").trim();
    if (!words) continue;
    if (/^chapter\b/i.test(words) && words.length < 60)
      chapters.push({ title: words, text: [words] });
    else if (chapters.length) chapters.at(-1).text.push(words);
  }
  return chapters;
}

const id = (book, kind, n) => `${book}-0000-4000-8${kind}00-${String(n).padStart(12, "0")}`;

function build(key, facts, source) {
  let seq = 0;
  let words = 0;
  const book = id(key, 0, 0);
  const chapters = source.map(({ title, text }, index) => {
    const first_seq = seq + 1;
    const passages = text.map((content, i) => {
      seq += 1;
      words += content.split(" ").length;
      const kind =
        i === 0
          ? "heading"
          : /^[*\s]+$/.test(content)
            ? "break"
            : content.includes("\n")
              ? "verse"
              : "text";
      return {
        id: id(key, 2, seq),
        seq,
        stable_key: `${index}.${i}`,
        kind,
        content,
        source_location: {},
      };
    });
    return {
      id: id(key, 1, index + 1),
      ordinal: index + 1,
      title,
      first_seq,
      last_seq: seq,
      passages,
    };
  });
  return {
    id: book,
    ...facts,
    chapter_count: chapters.length,
    passage_count: seq,
    word_count: words,
    chapters,
  };
}

const text = (title, author) => ({
  title,
  author,
  format: "txt",
  rights_note: null,
  imported: true,
});

export const ALICE = build(
  "a11ce000",
  {
    title: "Alice's Adventures in Wonderland",
    author: "Lewis Carroll",
    format: "epub",
    edition_label: "Project Gutenberg",
    rights_note: "Public domain",
    imported: false,
  },
  alice(),
);
export const HOME = build(
  "40ae0000",
  {
    title: "The Home and the World",
    author: "Rabindranath Tagore",
    format: "txt",
    edition_label: "Translated by Surendranath Tagore, 1919",
    rights_note: "Public domain",
    imported: false,
  },
  home(),
);
export const makeText = (key, title, author, chapters) =>
  build(key, { ...text(title, author), edition_label: null }, chapters);

/** The place of the first passage that holds these words. */
export function find(book, words) {
  for (const chapter of book.chapters)
    for (const passage of chapter.passages)
      if (passage.content.includes(words)) return { ...passage, chapter };
  throw new Error(`Not in ${book.title}: ${words}`);
}
