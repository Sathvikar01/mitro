// A mocked provider for work on the interface: the sign-in service and the Mitro API behind one
// function `handler(request, response)`. It makes no paid call, keeps everything in memory, and gives
// each sign-in its own data. This module starts nothing: server.mjs does that.
//
// The name in the email picks the reader: new@, reader@ or a language such as telugu@, at any domain. Every
// password works, but "wrong-password" is refused. A sign-up without an email makes a guest.
import { randomUUID } from "node:crypto";

import { makeText } from "./books.mjs";
import { readFile } from "./files.mjs";
import { ago, chapterAt, citation, newReader, seed } from "./reader.mjs";
import { answerFor, briefingFor, recapFor } from "./words.mjs";

const MODEL = Number(process.env.MOCK_DELAY ?? 700); // Long enough to see the waiting states.
// The voices of the landing page. There is no English one, so an English reader hears Kannada.
const sound = ({ language }) =>
  readFile(`web/public/voices/${language === "en" ? "kn" : language}.mp3`);

const LASTS = 36_000; // Seconds, for a session.
const readers = new Map(); // By id. Each sign-in makes a new reader.
const gone = new Set(); // The ids of deleted accounts. Their tokens do not bring them back.
const slow = (ms) => new Promise((done) => setTimeout(done, ms));

class Refused extends Error {
  constructor(status, code, message) {
    super(message);
    Object.assign(this, { status, code });
  }
}
function needAccount(reader, message) {
  if (reader.guest) throw new Refused(403, "account_needed", message);
}
function must(thing, name) {
  if (!thing) throw new Refused(404, "not_found", `This ${name} does not exist.`);
  return thing;
}
const isPage = (m) => m.status === "active" && m.kind !== "preference";
const pageOf = (reader, id) =>
  must(
    reader.memories.find((m) => m.id === id && isPage(m)),
    "page",
  );
const pairOf = (one, two) => [one, two].sort().join(" ");
const bookOf = (reader, id) => must(reader.books.get(id), "book");
function passageOf(book, id) {
  const chapter = book.chapters.find((c) => c.passages.some((p) => p.id === id));
  return { ...must(chapter, "passage").passages.find((p) => p.id === id), chapter };
}
const profile = (reader) => ({
  id: reader.id,
  display_name: null,
  answer_language: reader.language,
  is_synthetic: true,
  is_guest: reader.guest,
  history_consent_at: reader.consent,
});

function shown(reader, { chapters, ...facts }) {
  const place = reader.places.get(facts.id);
  const chapter = place && chapterAt({ chapters }, place.current_seq);
  return {
    ...facts,
    current_seq: null,
    furthest_seq: null,
    completed_at: null,
    last_read_at: null,
    ...place,
    current_passage_id: chapter?.passages.find((p) => p.seq === place.current_seq).id ?? null,
    current_chapter: chapter?.ordinal ?? null,
    current_chapter_title: chapter?.title ?? null,
  };
}

const lastRead = (reader) =>
  [...reader.places]
    .filter(([, place]) => !place.completed_at)
    .sort(([, a], [, b]) => b.last_read_at.localeCompare(a.last_read_at))[0]?.[0];

function pause(reader, days) {
  const until = new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);
  reader.settings.paused_until = days ? until : null;
}

function planOf(reader, book) {
  const place = reader.places.get(book.id);
  if (!place || place.completed_at) return null;
  const chapter = chapterAt(book, place.current_seq);
  const minutes = reader.plan ?? reader.settings.daily_minutes;
  let words = 0;
  let to_seq = place.current_seq;
  for (const passage of chapter.passages) {
    if (passage.seq <= place.current_seq || words >= minutes * 100) continue;
    words += passage.content.split(" ").length;
    to_seq = passage.seq;
  }
  return {
    book_id: book.id,
    minutes,
    from_seq: place.current_seq,
    to_seq,
    words,
    ends_chapter: to_seq === chapter.last_seq,
    chapter_title: chapter.title,
  };
}
const briefing = (reader, book) =>
  briefingFor({
    reader,
    book,
    place: reader.places.get(book.id),
    plan: planOf(reader, book),
    chapterAt,
  });

/** What Mitro noticed about one memory of an answer. */
function livingOf(reader, id) {
  const thread = reader.insights.find((i) => i.kind === "thread" && i.pages.some(isThat(id)));
  return {
    earlier: reader.insights.find((i) => i.kind === "change")?.pages[0] ?? null,
    thread: thread ? { id: thread.id, reason: thread.reason, pages: thread.pages } : null,
  };
}
const isThat = (id) => (page) => page.memory_id === id;

function answer(reader, book, asked, quiet) {
  const { question, answer_language, input_mode, selections = [], preset = null } = asked;
  const [first] = selections;
  const furthest = reader.places.get(book.id)?.furthest_seq ?? 1;
  const limit = Math.min(furthest, asked.up_to_seq ?? furthest);
  const chapter = chapterAt(book, limit);
  const source = first
    ? passageOf(book, first.passage_id)
    : { ...chapter.passages.find((p) => p.kind === "text"), chapter };
  const quote = first
    ? source.content.slice(first.start_offset, first.end_offset)
    : source.content.split(/(?<=[.!?;])\s/)[0].slice(0, 160);
  const own = !quiet && /did I|compare/.test(question) ? reader.reflections[0] : null;
  const known =
    !quiet && /meeting/.test(question)
      ? reader.memories.find((m) => m.status === "active" && m.kind === "semantic")
      : null;
  const status = own
    ? "from_memory"
    : /how does it end/i.test(question)
      ? "declined_spoiler"
      : /weather/i.test(question)
        ? "not_in_text"
        : "answered";
  const made = {
    question_event_id: randomUUID(),
    explanation_event_id: randomUUID(),
    status,
    kind: preset === "translate" ? "translation" : "explanation",
    answer: answerFor(answer_language, preset, status),
    answer_language,
    citations: status === "answered" ? [citation(source, quote)] : [],
    memories: own
      ? [
          {
            memory_id: null,
            kind: "own_words",
            event_id: own.event_id,
            type: "REFLECTION_RECORDED",
            created_at: own.created_at,
            about: null,
            book_id: book.id,
            book_title: book.title,
            seq: null,
            chapter_title: chapter.title,
            text: own.payload.text,
            note: `You wrote: “${own.payload.text}”`,
          },
        ]
      : known
        ? [
            {
              memory_id: known.id,
              kind: known.kind,
              text: known.text,
              note: `You noted: “${known.evidence.at(-1).words}”`,
              ...livingOf(reader, known.id),
            },
          ]
        : [],
  };
  const { question_event_id, explanation_event_id, memories, ...explanation } = made;
  reader.questions.unshift({
    event_id: question_event_id,
    created_at: ago(0),
    book_id: book.id,
    book_title: book.title,
    question: {
      question,
      selection: first ? quote : null,
      input_mode,
      preset,
      answer_language,
      furthest_seq: limit,
    },
    explanation_event_id,
    explanation,
    memories,
  });
  return made;
}

function importText(reader, file) {
  const field = (name) => new RegExp(`^${name}: (.*)$`, "m").exec(file)?.[1].trim();
  if (!field("Title"))
    throw new Refused(422, "no_text", "Mitro finds no text in this file. Try an EPUB instead.");
  const chapters = file
    .split(/^(?=CHAPTER )/m)
    .slice(1)
    .map((part) => part.split(/\r?\n\s*\r?\n/).flatMap((block) => block.trim() || []))
    .map((text) => ({ title: text[0], text }));
  const book = makeText(randomUUID().slice(0, 8), field("Title"), field("Author"), chapters);
  reader.books.set(book.id, book);
  return { book: shown(reader, book), created: true };
}

function state(reader, { statement, book_id, passage_id, session_id }) {
  const { event_type, ...payload } = statement;
  const book = book_id ? bookOf(reader, book_id) : null;
  const made = {
    event_id: randomUUID(),
    created_at: ago(0),
    book_id: book?.id ?? null,
    book_title: book?.title ?? null,
    payload,
  };
  if (payload.preference === "answer_language") {
    reader.language = payload.value; // The history does not show this choice.
    return made;
  }
  const isWish = event_type === "PREFERENCE_STATED";
  (isWish ? reader.preferences : reader.reflections).unshift(made);
  if (payload.scope === "session") {
    reader.wishes.unshift({ event_id: made.event_id, text: payload.value, session: session_id });
    return made;
  }
  const words = payload.text ?? payload.value;
  const passage = book && passage_id && passageOf(book, passage_id);
  const { event_id, created_at, book_title } = made;
  reader.memories.unshift({
    id: randomUUID(),
    kind: isWish ? "preference" : "semantic",
    text: `The reader said: ${words}`,
    status: "active",
    book_id: made.book_id,
    book_title,
    supersedes_id: null,
    corrected: false,
    saved: false,
    pin: null,
    created_at,
    updated_at: created_at,
    evidence: [
      {
        event_id,
        type: event_type,
        created_at,
        words,
        about: null,
        book_id: made.book_id,
        book_title,
        seq: passage?.seq ?? null,
        chapter_title: passage?.chapter.title ?? null,
      },
    ],
  });
  return made;
}

const API = {
  "GET /me": (reader) => profile(reader),
  "PATCH /me": (reader, { body }) => {
    reader.consent = body.history_consent ? ago(0) : null;
    return profile(reader);
  },
  "DELETE /me": (reader) => {
    gone.add(reader.id);
    readers.delete(reader.id);
  },
  "POST /sample": (reader) => {
    if (!reader.guest)
      throw new Refused(403, "guests_only", "The sample is only for a visitor without an account.");
    const { places, sessions, highlights, questions, reflections, memories } = reader;
    if (
      places.size ||
      [sessions, highlights, questions, reflections, memories].some((l) => l.length)
    )
      throw new Refused(409, "not_empty", "You already have a reading history here.");
    seed(reader);
  },
  "GET /books": (reader) => [...reader.books.values()].map((book) => shown(reader, book)),
  "POST /books": async (reader, { raw }) => {
    needAccount(reader, "Create a free account to add your own books.");
    await slow(MODEL);
    return importText(reader, raw.toString("utf8"));
  },
  "GET /books/:id": (reader, { id }) => {
    const book = bookOf(reader, id);
    const chapters = book.chapters.map((chapter) => ({ ...chapter, passages: undefined }));
    return { ...shown(reader, book), chapters };
  },
  "DELETE /books/:id": (reader, { id }) => {
    bookOf(reader, id);
    reader.books.delete(id);
    reader.places.delete(id);
  },
  "GET /books/:id/chapters/:n": (reader, { id, n }) =>
    must(bookOf(reader, id).chapters[n - 1], "chapter"),
  "GET /books/:id/search": (reader, { id, query }) => {
    const book = bookOf(reader, id);
    const up_to_seq = reader.places.get(id)?.furthest_seq ?? 1;
    const words = query.get("q").toLowerCase();
    const results = book.chapters.flatMap((chapter) =>
      chapter.passages
        .filter((p) => p.seq <= up_to_seq && p.content.toLowerCase().includes(words))
        .map((p) => {
          const at = Math.max(0, p.content.toLowerCase().indexOf(words) - 50);
          return {
            passage_id: p.id,
            seq: p.seq,
            chapter_title: chapter.title,
            excerpt: `${at ? "…" : ""}${p.content.slice(at, at + 130)}…`,
          };
        }),
    );
    return { up_to_seq, results: results.slice(0, 20) };
  },
  "POST /books/:id/sessions": (reader, { id, body }) => {
    const book = bookOf(reader, id);
    const { title } = chapterAt(book, reader.places.get(id)?.current_seq ?? 1);
    if (body.without_memory)
      reader.sessions.unshift({
        ...{ id: body.session_id, book_id: id, book_title: book.title, without_memory: true },
        ...{ started_at: ago(0), last_activity_at: ago(0), ended_at: null },
        ...{ start_chapter: title, end_chapter: title, start_seq: 1, end_seq: 1 },
        ...{ questions: 0, highlights: 0 },
      });
    return {};
  },
  "POST /sessions/:id/end": (reader, { id }) => {
    reader.wishes = reader.wishes.filter((wish) => wish.session !== id);
  },
  "GET /sessions/:id/wishes": (reader, { id }) => reader.wishes.filter((w) => w.session === id),
  "PUT /books/:id/progress": (reader, { id, body }) => {
    const book = bookOf(reader, id);
    const { seq } = passageOf(book, body.passage_id);
    const old = reader.places.get(id) ?? { furthest_seq: 1, completed_at: null };
    // The server takes a long "read" step as a jump too (MAX_READ_STEP).
    const jump =
      body.movement === "jump" || (body.movement === "read" && seq - old.furthest_seq > 120);
    const furthest_seq = jump ? old.furthest_seq : Math.max(old.furthest_seq, seq);
    const done = furthest_seq >= book.passage_count ? ago(0) : null;
    const place = {
      current_seq: seq,
      furthest_seq,
      completed_at: old.completed_at ?? done,
      last_read_at: ago(0),
    };
    reader.places.set(id, place);
    reader.week[6] = true;
    return place;
  },
  "GET /books/:id/highlights": (reader, { id, query }) => {
    const chapter = Number(query.get("chapter"));
    return reader.highlights.filter(
      (h) =>
        h.book_id === id && (!chapter || chapterAt(bookOf(reader, id), h.seq).ordinal === chapter),
    );
  },
  "POST /books/:id/highlights": (reader, { id, body }) => {
    const book = bookOf(reader, id);
    const passage = passageOf(book, body.passage_id);
    const made = {
      ...body,
      book_id: id,
      quote: passage.content.slice(body.start_offset, body.end_offset),
      note: null,
      created_at: ago(0),
      book_title: book.title,
      chapter_title: passage.chapter.title,
      seq: passage.seq,
    };
    reader.highlights.unshift(made);
    return made;
  },
  "PATCH /highlights/:id": (reader, { id, body }) => {
    const highlight = must(
      reader.highlights.find((h) => h.id === id),
      "highlight",
    );
    return Object.assign(highlight, { note: body.note || null });
  },
  "DELETE /highlights/:id": (reader, { id }) => {
    reader.highlights = reader.highlights.filter((h) => h.id !== id);
  },
  "POST /books/:id/transcriptions": async () => {
    await slow(MODEL);
    const transcript = "ಆಲಿಸ್ ಯಾಕೆ ಬೇಸರಗೊಂಡಿದ್ದಳು?";
    return { transcript_event_id: randomUUID(), transcript, detected_language: "kn" };
  },
  "POST /books/:id/questions": async (reader, { id, body, quiet }) => {
    await slow(MODEL);
    return answer(reader, bookOf(reader, id), body, quiet);
  },
  "POST /books/:id/words": async (reader, { id, body }) => {
    await slow(MODEL);
    const { content } = passageOf(bookOf(reader, id), body.passage_id);
    const kannada = body.language === "kn";
    return {
      quote: content.slice(body.start_offset, body.end_offset),
      word: kannada ? "ಉದಾಹರಣೆ" : "an example",
      meaning: kannada
        ? "ಇದು ಪರೀಕ್ಷೆಗಾಗಿ ಸಿದ್ಧಪಡಿಸಿದ ಅರ್ಥ."
        : "This is a prepared meaning for the test site.",
      language: body.language,
    };
  },
  "POST /books/:id/comparison": (reader, { id, body, quiet }) => {
    const asked = body.question.toLowerCase().match(/\p{L}{5,}/gu) ?? [];
    const about = (text) => asked.some((word) => text.toLowerCase().includes(word));
    const side = (book, limit) => {
      const passages = book.chapters.flatMap((c) =>
        c.passages.map((p) => ({ ...p, chapter_title: c.title })),
      );
      return {
        book_id: book.id,
        book_title: book.title,
        up_to_seq: limit,
        places: passages
          .filter((p) => p.kind === "text" && p.seq <= limit && about(p.content))
          .slice(0, 2)
          .map(({ id, seq, chapter_title, content }) => ({
            passage_id: id,
            seq,
            chapter_title,
            text: content,
          })),
        words: quiet
          ? null
          : reader.memories
              .filter((m) => isPage(m) && m.book_id === book.id)
              .flatMap((m) => m.evidence.map((event) => ({ ...event, memory_id: m.id })))
              .filter((event) => event.words && event.seq <= limit)
              .map(({ words, ...event }) => ({
                ...event,
                kind: "own_words",
                text: words,
                note: `You noted: “${words}”`,
              })),
      };
    };
    const read = reader.places.get(id)?.furthest_seq ?? 0;
    const other = reader.places.get(body.with_book)?.furthest_seq ?? 0;
    return {
      question: body.question,
      sides: [
        side(bookOf(reader, id), Math.min(read, body.up_to_seq ?? read)),
        side(bookOf(reader, body.with_book), other),
      ],
    };
  },
  "POST /explanations/:id/audio": async (reader) => {
    await slow(MODEL / 2);
    return sound(reader);
  },
  "GET /history": (reader, { query }) => {
    const only = query.get("type");
    const wanted = (type, item) =>
      !only || type === only || (only === "note" && (type === "reflection" || item.note));
    const lists = {
      sessions: ["session", "started_at"],
      questions: ["question", "created_at"],
      reflections: ["reflection", "created_at"],
      preferences: ["wish", "created_at"],
      highlights: ["highlight", "created_at"],
    };
    const all = Object.entries(lists)
      .flatMap(([list, [type, time]]) =>
        reader[list]
          .filter((item) => wanted(type, item))
          .map((item) => ({ list, item, mark: `${item[time]}_${item.id ?? item.event_id}` })),
      )
      .sort((a, b) => (a.mark < b.mark ? 1 : -1));
    const rest = all.filter(({ mark }) => mark < (query.get("before") ?? "~"));
    const page = rest.slice(0, Number(query.get("limit") ?? 100));
    return {
      ...Object.fromEntries(
        Object.keys(lists).map((name) => [
          name,
          page.filter(({ list }) => list === name).map(({ item }) => item),
        ]),
      ),
      next: rest.length > page.length ? page.at(-1).mark : null,
    };
  },
  "GET /books/:id/questions": (reader, { id, query }) => {
    const chapter = bookOf(reader, id).chapters.find(
      (c) => c.ordinal === Number(query.get("chapter")),
    );
    const here = new Set(chapter?.passages.map((p) => p.id));
    const inUse = ({ memory_id }) =>
      !memory_id || reader.memories.some((m) => m.id === memory_id && m.status === "active");
    return reader.questions
      .filter((q) => here.has(q.explanation?.citations[0]?.passage_id))
      .map((q) => ({ ...q, memories: q.memories.filter(inUse) }));
  },
  "DELETE /history": (reader) => {
    for (const name of ["sessions", "questions", "reflections", "preferences", "highlights"])
      reader[name] = [];
    reader.memories = [];
    reader.places.clear();
    reader.seeded = false;
  },
  "DELETE /events/:id": (reader, { id }) => {
    for (const name of ["questions", "reflections", "preferences", "wishes"])
      reader[name] = reader[name].filter((event) => event.event_id !== id);
    reader.memories = reader.memories.filter((m) => !m.evidence.some((e) => e.event_id === id));
  },
  "POST /statements": (reader, { body }) => state(reader, body),
  "GET /memories": (reader, { query }) => {
    const partOf = (m) =>
      m.status !== "active" ? "closed" : m.kind === "preference" ? "wishes" : "pages";
    const mark = (m) => `${m.updated_at}_${m.id}`;
    const fits = (name, value) => !query.get(name) || query.get(name) === value;
    const words = (query.get("q") ?? "").toLowerCase().split(/\s+/);
    const textOf = (m) => [m.text, ...m.evidence.flatMap((e) => [e.words, e.about])].join(" ");
    const later = (e) =>
      e.book_id === query.get("here") && e.seq > Number(query.get("up_to_seq") ?? Infinity);
    return reader.memories
      .filter((m) => !m.evidence.some(later))
      .filter((m) => fits("part", partOf(m)) && fits("book_id", m.book_id))
      .filter((m) => fits("kind", m.kind) && fits("in_use", String(m.status === "active")))
      .filter((m) => words.every((word) => textOf(m).toLowerCase().includes(word)))
      .filter((m) => mark(m) < (query.get("before") ?? "~"))
      .sort((a, b) => (mark(a) < mark(b) ? 1 : -1))
      .slice(0, 100);
  },
  "PUT /memories/pins": (reader, { body }) => {
    const pinned = reader.memories.filter((m) => m.pin && m.status === "active");
    const now = pinned.sort((a, b) => a.pin - b.pin).map((m) => m.id);
    if (String(now) !== String(body.before))
      throw new Refused(
        409,
        "pins_changed",
        "Your pinned wishes changed a moment ago. Look again.",
      );
    for (const m of reader.memories) m.pin = body.memory_ids.indexOf(m.id) + 1 || null;
  },
  "GET /memories/archive": (reader, { query }) => {
    const here = (e) => e.seq <= (reader.places.get(e.book_id)?.current_seq ?? Infinity);
    const pages = reader.memories
      .filter(isPage)
      .filter((m) => query.get("up_to") !== "here" || m.evidence.every(here));
    return [...reader.books.values()]
      .map(({ id, title, author, edition_label = null, created_at = ago(9) }) => ({
        ...{ id, title, author, edition_label, created_at },
        pages: pages.filter((m) => m.book_id === id).length,
      }))
      .filter((book) => book.pages);
  },
  // Not a real archive. A journey looks at what the page asks for.
  "POST /memories/archive": (_, { body }) => Buffer.from(JSON.stringify(body)),
  "GET /memories/books": (reader) => {
    const pages = reader.memories.filter((m) => m.status === "active" && m.kind !== "preference");
    return [...reader.books.values()]
      .filter((book) => pages.some((m) => m.book_id === book.id))
      .map(({ id, title, author, edition_label = null, created_at = ago(9) }) => ({
        id,
        title,
        author,
        edition_label,
        created_at,
      }));
  },
  "POST /memories": (reader, { body }) => {
    const mark = reader.highlights.find((h) => h.id === body.highlight_id);
    const thought = reader.reflections.find((r) => r.event_id === body.event_id);
    const { event_id = mark?.id, created_at, book_id, book_title } = must(mark ?? thought, "note");
    const words = mark?.note ?? thought.payload.text;
    const text = (body.text ?? words).split(/\s+/).filter(Boolean).join(" ");
    const same = reader.memories.find((m) => m.saved && m.text === text);
    if (same) return same;
    const older = reader.memories.find((m) => m.evidence.some((e) => e.event_id === event_id));
    if (older) older.status = "superseded";
    const evidence = older?.evidence ?? [
      {
        ...{ event_id, type: "ANNOTATION_CREATED", created_at, words, about: mark.quote },
        ...{ book_id, book_title, seq: mark.seq, chapter_title: mark.chapter_title },
      },
    ];
    const made = {
      ...{ id: randomUUID(), kind: "semantic", text, status: "active", saved: true, pin: null },
      ...{ book_id, book_title, supersedes_id: older?.id ?? null, corrected: false },
      ...{ created_at: ago(0), updated_at: ago(0), evidence },
    };
    reader.memories.unshift(made);
    return made;
  },
  "GET /memories/:id": (reader, { id }) =>
    must(
      reader.memories.find((m) => m.id === id),
      "memory",
    ),
  "GET /memories/:id/near": (reader, { id }) => {
    const page = pageOf(reader, id);
    return reader.memories
      .filter((m) => isPage(m) && m.book_id !== page.book_id)
      .filter((m) => !reader.hints.has(pairOf(id, m.id)))
      .filter((m) => !reader.links.some((l) => pairOf(l.one, l.two) === pairOf(id, m.id)))
      .slice(0, 3);
  },
  "GET /memory-links": (reader) => {
    const page = (id) => reader.memories.find((m) => m.id === id && isPage(m));
    return reader.links
      .map((link) => ({ ...link, one: page(link.one), two: page(link.two) }))
      .filter(({ one, two }) => one && two);
  },
  "POST /memory-links": (reader, { body: { one, two, relation, name } }) => {
    for (const id of [one, two]) pageOf(reader, id);
    const old = reader.links.find((l) => pairOf(l.one, l.two) === pairOf(one, two));
    const link = old ?? { id: randomUUID(), created_at: ago(0), one, two };
    Object.assign(link, { relation, name });
    if (!old) reader.links.unshift(link);
    reader.hints.delete(pairOf(one, two));
    return { id: link.id };
  },
  "PUT /memory-links/hidden": (reader, { body: { one, two } }) => {
    reader.hints.add(pairOf(one, two));
  },
  "DELETE /memory-links/:id": (reader, { id }) => {
    const link = must(
      reader.links.find((l) => l.id === id),
      "link",
    );
    reader.links = reader.links.filter((l) => l !== link);
    reader.hints.add(pairOf(link.one, link.two));
  },
  "GET /memories/:id/versions": (reader, { id }) => {
    let first = must(
      reader.memories.find((m) => m.id === id),
      "memory",
    );
    const older = (m) => reader.memories.find((o) => o.id === m.supersedes_id);
    while (older(first)) first = older(first);
    const line = [];
    for (let m = first; m; m = reader.memories.find((n) => n.supersedes_id === m.id)) line.push(m);
    const fixes = (m) => m?.evidence.some((e) => e.type === "MEMORY_CORRECTED");
    return line.map((m, i) => {
      const mistaken = Boolean(fixes(line[i + 1])) && !fixes(m) && !m.saved;
      const change = m.saved ? "kept" : fixes(m) ? "corrected" : "changed";
      return {
        ...{ id: m.id, status: m.status, change: i ? change : "first", words: m.evidence },
        ...{ understood: mistaken || m.saved || fixes(m) ? null : m.text, mistaken },
        processed_at: m.created_at,
        closed_at: m.status === "retracted" ? m.updated_at : null,
      };
    });
  },
  "POST /memories/consolidation": async () => {
    await slow(MODEL);
    return { outcome: "idle" };
  },
  "POST /memories/:id/correction": (reader, { id, body }) => {
    const old = must(
      reader.memories.find((m) => m.id === id),
      "memory",
    );
    Object.assign(old, { status: "superseded", corrected: true, updated_at: ago(0) });
    const corrected = {
      ...old.evidence[0],
      event_id: randomUUID(),
      type: "MEMORY_CORRECTED",
      created_at: ago(0),
      words: body.text,
    };
    const made = randomUUID();
    reader.memories.unshift({
      ...old,
      id: made,
      text: body.text,
      status: "active",
      supersedes_id: id,
      corrected: false,
      created_at: ago(0),
      updated_at: ago(0),
      evidence: [corrected],
    });
    for (const link of reader.links)
      for (const end of ["one", "two"]) if (link[end] === id) link[end] = made;
    return { id: made };
  },
  "POST /memories/:id/every-book": (reader, { id }) => {
    const old = must(
      reader.memories.find((m) => m.id === id),
      "memory",
    );
    Object.assign(old, { status: "superseded", wider: true, updated_at: ago(0) });
    const more = {
      supersedes_id: id,
      wider: false,
      book_id: null,
      book_title: null,
      status: "active",
    };
    const made = { ...old, ...more, id: randomUUID(), created_at: ago(0), updated_at: ago(0) };
    reader.memories.unshift(made);
    return { id: made.id };
  },
  "POST /memories/:id/retraction": (reader, { id }) => {
    const memory = must(
      reader.memories.find((m) => m.id === id),
      "memory",
    );
    Object.assign(memory, { status: "retracted", updated_at: ago(0) });
  },
  "POST /memories/:id/restoration": (reader, { id }) => {
    const memory = must(
      reader.memories.find((m) => m.id === id),
      "memory",
    );
    Object.assign(memory, { status: "active", updated_at: ago(0) });
  },
  "DELETE /memories/:id": (reader, { id }) => {
    for (let next = id; next;) {
      const gone = reader.memories.find((m) => m.id === next);
      reader.memories = reader.memories.filter((m) => m !== gone);
      next = gone?.supersedes_id;
    }
  },
  "GET /companion/today": (reader, { query }) => {
    const id = query.get("book_id") ?? lastRead(reader);
    const book = reader.books.get(id);
    const place = reader.places.get(id);
    return {
      book: book ? { id, title: book.title } : null,
      briefing: place && reader.written.has(id) ? briefing(reader, book) : null,
      hidden: reader.hidden.has(id),
      plan: book ? planOf(reader, book) : null,
      week: { days: reader.week, minutes: reader.week.filter(Boolean).length * 14 },
      connections: reader.connections,
    };
  },
  "GET /companion/habits": () => ({
    today: new Date().toISOString().slice(0, 10),
    streak: {
      current: 4,
      longest: 9,
      read_today: false,
      at_risk: true,
      freezes: 1,
      freezes_most: 2,
      freeze_every: 7,
      frozen: [],
    },
    goal: { minutes: 6, goal: 15 },
    year: { year: new Date().getFullYear(), finished: 1, goal: 12 },
    milestones: [{ kind: "streak", count: 7, now: 4, reached_on: null }],
  }),
  "POST /companion/briefing": async (reader, { body }) => {
    await slow(MODEL);
    const book = bookOf(reader, body.book_id);
    if (!reader.places.has(book.id)) throw new Refused(409, "nothing_to_say", "Read a page first.");
    reader.written.add(book.id);
    reader.story ||= Boolean(body.story);
    return briefing(reader, book);
  },
  "PUT /companion/briefing/hidden": (reader, { body }) => {
    reader.hidden[body.hidden ? "add" : "delete"](body.book_id);
  },
  "POST /companion/briefings/:id/audio": async (reader) => {
    await slow(MODEL / 2);
    return sound(reader);
  },
  "POST /companion/recap": async (reader, { body }) => {
    await slow(MODEL);
    const book = bookOf(reader, body.book_id);
    const place = reader.places.get(book.id);
    if (!place) throw new Refused(409, "nothing_to_retell", "Read a few pages first.");
    return recapFor(reader, book, place);
  },
  "POST /companion/replies": async (reader, { body }) => {
    await slow(MODEL);
    const book = bookOf(reader, body.book_id);
    const [, count] = /(\d+|five|ten|twenty) minutes/i.exec(body.text) ?? [];
    if (count) {
      reader.plan = { five: 5, ten: 10, twenty: 20 }[count.toLowerCase()] ?? Number(count);
      const text = "Good. Here is a shorter plan for today.";
      return { kind: "plan", text, plan: planOf(reader, book) };
    }
    if (body.text.trim().endsWith("?")) {
      const asked = { ...body, question: body.text, answer_language: reader.language };
      return { kind: "answer", text: "", answer: answer(reader, book, asked) };
    }
    if (/^not today$/i.test(body.text.trim())) {
      pause(reader, 1);
      return { kind: "quiet", text: "No more messages today. The next one can come tomorrow." };
    }
    return { kind: "noted", text: "I will keep this thought with the chapter." };
  },
  "GET /companion/settings": (reader) => ({
    ...reader.settings,
    answer_language: reader.language,
  }),
  "PATCH /companion/settings": (reader, { body: { pause_days, ...changes } }) => {
    Object.assign(reader.settings, changes);
    if (pause_days !== undefined) pause(reader, pause_days);
    return { ...reader.settings, answer_language: reader.language };
  },
  "POST /companion/telegram/link": (reader) => {
    needAccount(reader, "Create a free account to get messages in Telegram.");
    // The next look at the settings finds the chat linked.
    reader.settings.telegram.linked = reader.settings.push_enabled = true;
    return { url: "https://t.me/mitro_mock_bot?start=mock" };
  },
  "DELETE /companion/telegram": (reader) => {
    reader.settings.telegram.linked = false;
  },
  "GET /insights": (reader) => reader.insights,
  "POST /insights/seen": (reader, { body }) => {
    for (const insight of reader.insights) insight.seen ||= body.ids.includes(insight.id);
  },
  "POST /insights/:id/dismissal": (reader, { id }) => {
    reader.insights = reader.insights.filter((insight) => insight.id !== id);
  },
  "POST /books/:id/moments": (reader, { id, body, quiet }) => {
    const book = bookOf(reader, id);
    const chapter = chapterAt(book, body.seq);
    const passage = chapter.passages.find((p) => p.seq >= body.seq && p.kind === "text");
    const next = !quiet && passage && reader.moments.shift();
    if (!next) return { moment: null };
    const quote = passage.content.split(/(?<=[.!?;])\s/)[0].slice(0, 160);
    const place = { seq: passage.seq, passage_id: passage.id, quote };
    return { moment: { id: randomUUID(), ...next, ...place } };
  },
  "POST /moments/:id/dismissal": () => undefined,
  "GET /connections": (reader) => reader.connections,
  "POST /connections/refresh": () => ({ outcome: "idle" }),
  "POST /connections/:id/dismissal": (reader, { id }) => {
    reader.connections = reader.connections.filter((c) => c.id !== id);
  },
};
const routes = Object.entries(API).map(([rule, run]) => {
  const [method, where] = rule.split(" ");
  return { method, match: new RegExp(`^${where.replace(/:(\w+)/g, "(?<$1>[^/]+)")}$`), run };
});

// Everything the provider must know to bring a reader back stands in the token itself. So a visitor
// stays signed in when the server restarts, or when a second copy of it gets the request. What the
// reader did in the meantime is lost then: this is a mocked provider, without a database.
function tokenOf(reader) {
  const part = (value) => Buffer.from(JSON.stringify(value)).toString("base64url");
  const claims = {
    sub: reader.id,
    aud: "authenticated",
    role: "authenticated",
    exp: Math.floor(Date.now() / 1000) + LASTS,
    session_id: randomUUID(),
    email: reader.email,
    is_anonymous: reader.guest,
    seeded: reader.seeded,
  };
  return `${part({ alg: "HS256", typ: "JWT" })}.${part(claims)}.${part("mock")}`;
}

function readerOf(token) {
  let claims;
  try {
    claims = JSON.parse(Buffer.from(token.split(".")[1], "base64url"));
  } catch {
    return null; // No token, or not one of ours.
  }
  if (typeof claims?.sub !== "string") return null;
  if (gone.has(claims.sub))
    throw new Refused(403, "no_profile", "This account has no reader profile.");
  if (!readers.has(claims.sub)) {
    const { sub: id, email = "", is_anonymous: guest = false, seeded } = claims;
    readers.set(id, newReader(email, { id, guest, seeded }));
  }
  return readers.get(claims.sub);
}

const userOf = (reader) => ({
  id: reader.id,
  aud: "authenticated",
  role: "authenticated",
  email: reader.email,
  is_anonymous: reader.guest,
  app_metadata: {},
  user_metadata: {},
  identities: [],
  created_at: ago(reader.guest ? 0 : 40),
});

function session(reader) {
  const token = tokenOf(reader);
  return {
    access_token: token,
    refresh_token: token,
    token_type: "bearer",
    expires_in: LASTS,
    expires_at: Math.floor(Date.now() / 1000) + LASTS,
    user: userOf(reader),
  };
}

function signIn(method, where, query, body, token) {
  if (where === "/logout" || where === "/recover") return {};
  if (where === "/user") {
    const reader = readerOf(token);
    if (!reader) throw new Refused(401, "bad_jwt", "There is no session.");
    if (method === "PUT" && body.email && reader.guest) {
      if (body.email.startsWith("reader@"))
        throw new Refused(422, "email_exists", "This email address is already registered.");
      Object.assign(reader, { email: body.email, guest: false });
    }
    return userOf(reader);
  }
  if (query.get("grant_type") === "refresh_token") {
    const reader = readerOf(body.refresh_token);
    if (!reader) throw new Refused(400, "refresh_token_not_found", "There is no session.");
    return session(reader);
  }
  if (body.password === "wrong-password")
    throw new Refused(400, "invalid_credentials", "Invalid login credentials");
  const guest = where === "/signup" && !body.email; // `signInAnonymously` sends no email.
  if (!guest && !body.email) throw new Refused(400, "validation_failed", "An email is needed.");
  if (where === "/signup" && !guest && body.email.startsWith("reader@"))
    throw new Refused(422, "user_already_exists", "User already registered");
  const reader = newReader(body.email ?? "", { guest });
  readers.set(reader.id, reader);
  return session(reader);
}

async function handle(method, pathname, query, token, type, raw, quiet) {
  const body = type.includes("json") && raw.length ? JSON.parse(raw) : {};
  if (pathname.startsWith("/auth/v1")) return signIn(method, pathname.slice(8), query, body, token);
  const reader = readerOf(token);
  if (!reader) throw new Refused(401, "unauthorized", "Sign in first.");
  const where = pathname.replace("/api/v1", "");
  const route = must(
    routes.find((r) => r.method === method && r.match.test(where)),
    `address (${method} ${where})`,
  );
  return route.run(reader, { ...route.match.exec(where).groups, body, query, raw, quiet });
}

/** Answers one request. Give it to `createServer`, or export it as a serverless function. */
export async function handler(request, response) {
  const { pathname: full, searchParams } = new URL(request.url, "http://mock");
  const pathname = full.slice(Math.max(0, full.search(/\/(auth|api)\/v1\//))); // After any prefix.
  const headers = {
    "access-control-allow-origin": "*",
    "access-control-allow-headers": "authorization, *",
    "access-control-allow-methods": "*",
  };
  const send = (status, value, type = "application/json") =>
    response.writeHead(status, { ...headers, ...(value && { "content-type": type }) }).end(value);
  if (request.method === "OPTIONS") return send(204);
  const parts = [];
  for await (const chunk of request) parts.push(chunk);
  const type = request.headers["content-type"] ?? "";
  const token = request.headers.authorization?.replace("Bearer ", "");
  try {
    const raw = Buffer.concat(parts);
    const quiet = request.headers["x-mitro-memory"] === "off";
    const result = await handle(request.method, pathname, searchParams, token, type, raw, quiet);
    if (result === undefined) send(204);
    else if (Buffer.isBuffer(result)) send(200, result, "audio/mpeg");
    else send(200, JSON.stringify(result));
  } catch (error) {
    if (!(error instanceof Refused)) console.error(request.method, pathname, error);
    const { status = 500, code = "internal", message } = error;
    // The sign-in service and the API have different forms for an error.
    const problem = pathname.startsWith("/auth/v1")
      ? { code: status, error_code: code, msg: message }
      : { error: { code, message } };
    send(status, JSON.stringify(problem));
  }
}
