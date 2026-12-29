// One mocked reader: what they own, what they did, and what Mitro remembers of it.
import { randomUUID } from "node:crypto";

import { ALICE, find, HOME, makeText } from "./books.mjs";
import { answerFor } from "./words.mjs";

const LAMP = makeText("1a3b0000", "The Lamp of Hampi", "Mocked Author", [
  {
    title: "The Oil Seller",
    text: [
      "The Oil Seller",
      "Every evening the oil seller lit one lamp more than he had sold.",
      "Nobody asked him why, and he told nobody.",
      "On the seventh evening a child stood at his door and counted the lamps aloud.",
    ],
  },
  {
    title: "The Steps",
    text: [
      "The Steps",
      "The steps to the river were older than the names of the kings who had repaired them.",
      "She went down them slowly, as one reads a letter that has already been answered.",
    ],
  },
]);

const FERRY = makeText("fe770000", "The Last Ferry", "Mira Dev", [
  {
    title: "The Bell",
    text: [
      "The Bell",
      "At six every evening, Leela rang the brass bell at the end of the jetty. The tea seller put down his strainer. A nurse in white shoes came running from the dispensary. On the far bank a boy in a red shirt wheeled his bicycle to the water.",
      "The river was narrow here. A good shout would carry across it, but her grandfather had always insisted on the bell.",
      "“A shout belongs to somebody,” he used to say. “The bell is for everyone.”",
      "On Friday the new bridge would open. On Thursday, just before six, Leela went out to ring the bell and found a loop of frayed rope hanging from the beam.",
      "She looked down. Two small wet footprints led away along the boards.",
    ],
  },
  {
    title: "A Passenger Short",
    text: [
      "A Passenger Short",
      "The tea seller saw her waving and whistled through his fingers. The nurse arrived with her shoes in her hand. By the time they pushed off, every seat was taken.",
      "Halfway across, Leela noticed that the boy in the red shirt was missing. His bicycle stood against a tree, one wheel still turning.",
      "“He swam over this afternoon,” said the nurse. “He wanted to know what happens to a ferry when a bridge opens.”",
      "“And what did you tell him?”",
      "“That you were taking it up to the islands. Was I wrong?”",
      "Leela shook her head. There were three little islands above the bend. At low water the children could walk to school. In the rains they stayed home.",
      "As the boat bumped against the landing, a familiar sound came down the river. One clear note, a pause, and two more.",
    ],
  },
  {
    title: "The New Route",
    text: [
      "The New Route",
      "They found the boy at the bend. He had hung the bell from a low branch of the tamarind tree. Beneath it, a row of children sat with their schoolbags on their knees.",
      "“You’re early,” Leela told them. “I start on Monday.”",
      "The boy stood up. “We have to find out how long it takes. Otherwise how will we know when to leave home?”",
      "The nurse looked at her watch. The tea seller untied the rope.",
      "“All right,” said Leela. “From here to the school gate. You’ll have to count the walk as well.”",
      "It took them twenty-three minutes, including the time it took to go back for the bicycle.",
    ],
  },
]);

export const ago = (days, hours = 0, minutes = 0) =>
  new Date(Date.now() - ((days * 24 + hours) * 60 + minutes) * 60_000).toISOString();

export const chapterAt = (book, seq) =>
  book.chapters.find((c) => c.first_seq <= seq && seq <= c.last_seq) ?? book.chapters[0];

export const citation = (passage, quote) => ({
  seq: passage.seq,
  quote,
  passage_id: passage.id,
  chapter_title: passage.chapter.title,
});

const LANGUAGE = {
  kannada: "kn",
  hindi: "hi",
  telugu: "te",
  tamil: "ta",
  malayalam: "ml",
  marathi: "mr",
  bengali: "bn",
  gujarati: "gu",
  punjabi: "pa",
  odia: "or",
};

/** `seeded`: with a history. Without it, the name in the email decides. */
export function newReader(email, { id = randomUUID(), guest = false, seeded } = {}) {
  const kind = email.split("@")[0].split("+")[0];
  const reader = {
    id,
    email,
    guest,
    seeded: false,
    language: LANGUAGE[kind] ?? "en",
    consent: null,
    books: new Map([ALICE, HOME].map((book) => [book.id, book])),
    places: new Map(),
    highlights: [],
    questions: [],
    reflections: [],
    preferences: [],
    wishes: [], // Those for one session.
    sessions: [],
    memories: [],
    links: [],
    hints: new Set(), // The pairs that the reader does not want to see.
    connections: [],
    insights: [],
    moments: [], // They wait for the page that they belong to.
    hidden: new Set(),
    written: new Set(),
    told: new Set(),
    story: false,
    plan: null,
    week: Array(7).fill(false),
    settings: {
      push_enabled: false,
      brief_at: "07:30",
      timezone: "Asia/Kolkata",
      daily_minutes: 15,
      yearly_books: 12,
      words_per_minute: 180,
      paused_until: null,
      dreams_enabled: true,
      telegram: { available: true, linked: false },
    },
  };
  if (seeded ?? (!guest && kind !== "new")) seed(reader);
  if (email === "reader@example.test") reader.books.set(FERRY.id, FERRY);
  return reader;
}

export function seed(reader) {
  reader.seeded = true;
  reader.books.set(LAMP.id, LAMP);
  reader.week = [true, false, true, true, false, true, false];
  const place = (book, words, more) => {
    const { seq } = find(book, words);
    reader.places.set(book.id, {
      current_seq: seq,
      furthest_seq: seq,
      completed_at: null,
      ...more,
    });
  };
  place(ALICE, "Alice took up the fan", { last_read_at: ago(1, 2) });
  // The reader went back here after the reflection about the mirror.
  place(HOME, "The sky which gives light is blue", {
    furthest_seq: find(HOME, "It made me angry with my mirror.").seq,
    last_read_at: ago(3),
  });
  place(LAMP, "She went down them slowly", { completed_at: ago(12), last_read_at: ago(12) });

  const highlight = (book, quote, note, created_at) => {
    const passage = find(book, quote);
    const start_offset = passage.content.indexOf(quote);
    const made = {
      id: randomUUID(),
      book_id: book.id,
      passage_id: passage.id,
      start_offset,
      end_offset: start_offset + quote.length,
      quote,
      note,
      created_at,
      book_title: book.title,
      chapter_title: passage.chapter.title,
      seq: passage.seq,
    };
    reader.highlights.push(made);
    return made;
  };
  const reflect = (book, text, created_at) => {
    const made = {
      event_id: randomUUID(),
      created_at,
      book_id: book.id,
      book_title: book.title,
      payload: { text },
    };
    reader.reflections.push(made);
    return made;
  };
  const proof = (type, event_id, words, created_at, book = null, seq = null, about = null) => ({
    event_id,
    type,
    created_at,
    words,
    about,
    book_id: book?.id ?? null,
    book_title: book?.title ?? null,
    seq,
    chapter_title: book ? chapterAt(book, seq).title : null,
  });
  const remember = (kind, text, book, evidence, more = {}) => {
    const made = {
      id: randomUUID(),
      kind,
      text,
      status: "active",
      book_id: book?.id ?? null,
      book_title: book?.title ?? null,
      supersedes_id: null,
      corrected: false,
      saved: false,
      pin: null,
      created_at: evidence.created_at,
      updated_at: evidence.created_at,
      evidence: [evidence],
      ...more,
    };
    reader.memories.push(made);
    return made;
  };

  const eyes = highlight(
    ALICE,
    "suddenly a White Rabbit with pink eyes ran close by her",
    "The story starts here, with one odd detail.",
    ago(4, 1),
  );
  highlight(ALICE, "Curiouser and curiouser!", null, ago(1, 3));
  highlight(HOME, "The sky which gives light is blue", null, ago(3, 1));

  const argue = reflect(
    ALICE,
    "I argue with myself like Alice does, most of all before a big meeting.",
    ago(1, 3),
  );
  const mirror = reflect(HOME, "ನನ್ನ ಅಜ್ಜಿಯ ಮನೆಯ ಕನ್ನಡಿ ನೆನಪಾಯಿತು. ಅವರೂ ಹೀಗೆಯೇ ಮಾತನಾಡುತ್ತಿದ್ದರು.", ago(3, 1));
  const said = (event, book, words) =>
    proof(
      "REFLECTION_RECORDED",
      event.event_id,
      event.payload.text,
      event.created_at,
      book,
      find(book, words).seq,
      words,
    );
  const argues = remember(
    "semantic",
    "The reader argues with themselves, like Alice, before a big meeting.",
    ALICE,
    said(argue, ALICE, "You ought to be ashamed of yourself"),
  );
  remember(
    "semantic",
    "The mirror reminds the reader of their grandmother's house.",
    HOME,
    said(mirror, HOME, "It made me angry with my mirror."),
  );
  remember(
    "episodic",
    "The reader saw the first odd detail of the story in the White Rabbit.",
    ALICE,
    proof("ANNOTATION_CREATED", eyes.id, eyes.note, ago(34), ALICE, eyes.seq, eyes.quote),
  );
  const wish = (words, at) => proof("PREFERENCE_STATED", randomUUID(), words, at);
  const old = remember(
    "preference",
    "The reader wants every answer in simple English.",
    null,
    wish("Use simple English.", ago(40)),
    { status: "superseded" },
  );
  remember(
    "preference",
    "The reader wants short answers with examples from daily life.",
    null,
    wish("Short answers please, with examples from daily life.", ago(20)),
    { supersedes_id: old.id },
  );

  const ask = (question, input_mode, language, created_at, place) =>
    reader.questions.push({
      event_id: randomUUID(),
      created_at,
      book_id: ALICE.id,
      book_title: ALICE.title,
      question: {
        question,
        selection: null,
        input_mode,
        preset: null,
        answer_language: language,
        furthest_seq: place,
      },
      explanation_event_id: randomUUID(),
      explanation: {
        status: "answered",
        kind: "explanation",
        answer: answerFor(language),
        answer_language: language,
        citations: [
          citation(find(ALICE, "waistcoat-pocket"), "took a watch out of its waistcoat-pocket"),
        ],
      },
      memories: [],
    });
  const watch = find(ALICE, "waistcoat-pocket").seq;
  ask("ಮೊಲ ತನ್ನ ಜೇಬಿನಿಂದ ಏನು ತೆಗೆಯಿತು?", "voice", "kn", ago(4, 1), watch);
  const { furthest_seq } = reader.places.get(ALICE.id); // The reader came back to the first page.
  ask("Why is Alice so surprised by the watch?", "text", "en", ago(1, 3), furthest_seq);

  const session = (book, days, from, to, minutes, questions, highlights) =>
    reader.sessions.push({
      id: randomUUID(),
      book_id: book.id,
      book_title: book.title,
      started_at: ago(days, 3, minutes),
      last_activity_at: ago(days, 3),
      ended_at: ago(days, 3),
      start_chapter: chapterAt(book, from).title,
      end_chapter: chapterAt(book, to).title,
      start_seq: from,
      end_seq: to,
      without_memory: false,
      questions,
      highlights,
    });
  session(ALICE, 1, 20, 41, 22, 1, 1);
  session(HOME, 3, 1, 5, 14, 0, 1);
  session(ALICE, 4, 1, 20, 17, 1, 1);

  // What Mitro noticed between the thoughts. The words are here only: no page of the journal has them.
  const thought = (book, quote, words, said_at) => {
    const passage = find(book, quote);
    return {
      memory_id: randomUUID(),
      text: `The reader said: ${words}`,
      words,
      said_at,
      book_id: book.id,
      book_title: book.title,
      seq: passage.seq,
      chapter_title: passage.chapter.title,
    };
  };
  const { created_at } = argues.evidence[0];
  const arguing = {
    ...thought(
      ALICE,
      "You ought to be ashamed of yourself",
      "She scolds herself as I do.",
      created_at,
    ),
    memory_id: argues.id,
  };
  const lamps = thought(
    LAMP,
    "Nobody asked him why",
    "He keeps his own count and tells nobody. I do that too.",
    ago(13),
  );
  const alone = thought(
    HOME,
    "It made me angry with my mirror.",
    "Being alone with a mirror is still a kind of company.",
    ago(3),
  );
  const strange = thought(
    ALICE,
    "suddenly a White Rabbit with pink eyes ran close by her",
    "Alice is careless. She follows a rabbit and does not think once.",
    ago(4),
  );
  const brave = thought(
    ALICE,
    "Curiouser and curiouser!",
    "She is not careless. She wants to know, and that is brave.",
    ago(1),
  );
  const insight = (kind, reason, created_at, pages) =>
    reader.insights.push({
      id: randomUUID(),
      kind,
      reason,
      across_books: new Set(pages.map((page) => page.book_id)).size > 1,
      created_at,
      seen: false,
      pages,
    });
  insight("change", "First you called Alice careless, and later brave.", ago(1), [strange, brave]);
  insight(
    "thread",
    "In each of these, a person keeps company with their own thoughts.",
    ago(1, 1),
    [lamps, alone, arguing],
  );
  insight("thread", "Both times you write about a person who counts in secret.", ago(12), [
    lamps,
    strange,
  ]);
  reader.moments.push(
    { relation: "echoes", page: lamps },
    { relation: "against", page: strange },
    { relation: "answers", page: { ...alone, words: "Who is she when nobody looks at her?" } },
  );

  const side = (book, quote) => {
    const passage = find(book, quote);
    return {
      book_id: book.id,
      book_title: book.title,
      chapter_title: passage.chapter.title,
      seq: passage.seq,
      quote,
    };
  };
  reader.connections.push({
    id: randomUUID(),
    explanation: "In both passages, a person is not sure who they are now.",
    note: "You wrote that you argue with yourself before a big meeting.",
    memory_id: argues.id,
    language: "en",
    created_at: ago(1),
    a: side(ALICE, "You ought to be ashamed of yourself"),
    b: side(HOME, "It made me angry with my mirror."),
  });
}
