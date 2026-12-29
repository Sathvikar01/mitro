export type Language = "en" | "kn" | "hi" | "te" | "ta" | "ml" | "mr" | "bn" | "gu" | "pa" | "or";
/** The small card of a word: the usual word for it in the language of the answers, and what it means. */
export type WordMeaning = { quote: string; word: string; meaning: string; language: Language };

export type Movement = "read" | "jump" | "marked_read";

export type Profile = {
  id: string;
  display_name: string | null;
  answer_language: Language;
  is_synthetic: boolean;
  /** A visitor without an email and a password. */
  is_guest: boolean;
  history_consent_at: string | null;
};

export type Book = {
  id: string;
  title: string;
  author: string | null;
  format: "epub" | "pdf" | "txt";
  edition_label: string | null;
  rights_note: string | null;
  chapter_count: number;
  passage_count: number;
  word_count: number;
  imported: boolean;
  current_seq: number | null;
  current_passage_id: string | null;
  furthest_seq: number | null;
  completed_at: string | null;
  last_read_at: string | null;
  current_chapter: number | null;
  current_chapter_title: string | null;
};

/** What tells two books with the same title apart. */
export type Edition = Pick<Book, "id" | "title" | "author" | "edition_label"> & {
  created_at: string;
};

export type ChapterRef = {
  id: string;
  ordinal: number;
  title: string;
  first_seq: number;
  last_seq: number;
};
export type BookWithChapters = Book & { chapters: ChapterRef[] };

export type Passage = {
  id: string;
  seq: number;
  stable_key: string;
  kind: "heading" | "text" | "verse" | "break";
  content: string;
  source_location: { part?: number };
};
export type Chapter = ChapterRef & { passages: Passage[] };

export type Highlight = {
  id: string;
  book_id: string;
  passage_id: string;
  start_offset: number;
  end_offset: number;
  quote: string;
  note: string | null;
  created_at: string;
  book_title?: string;
  chapter_title?: string;
  seq?: number;
};

export type Selection = { passage_id: string; start_offset: number; end_offset: number };
export type PickedText = { selections: Selection[]; quote: string };

export type Citation = { seq: number; quote: string; passage_id: string; chapter_title: string };
export type AnswerStatus = "answered" | "not_in_text" | "declined_spoiler" | "from_memory";
export type AnswerKind = "explanation" | "translation";

/**
 * One memory that an answer used. `note` is the sentence about the reader in that answer.
 * For a question about the reader's own words there is no memory, but the event with those words.
 */
export type UsedMemory = {
  text: string;
  note: string | null;
  /** What the reader thought before a change of view. Older answers do not have it. */
  earlier?: Said | null;
  /** Other places of the same idea. Older answers do not have it. */
  thread?: { id: string; reason: string; pages: Said[] } | null;
} & (
  | { memory_id: string; kind: MemoryKind }
  | ({ memory_id: null; kind: "own_words" } & Omit<Evidence, "words">)
  // In a comparison, words of the reader can have a memory that they can change.
  | ({ memory_id: string; kind: "own_words" } & Omit<Evidence, "words">)
);

/** One earlier thought of the reader: `words` are theirs, and `text` is the sentence of Mitro. */
export type Said = {
  memory_id: string;
  text: string;
  words: string;
  said_at: string;
  book_id: string | null;
  book_title: string | null;
  seq: number | null;
  chapter_title: string | null;
};

/** What Mitro noticed between thoughts of the reader. The pages stand in the order of time. */
export type Insight = {
  id: string;
  kind: "thread" | "change";
  reason: string;
  across_books: boolean;
  created_at: string;
  seen: boolean;
  pages: Said[];
};

/** An earlier thought that belongs to the page that the reader has just reached. */
export type Moment = {
  id: string;
  relation: "answers" | "echoes" | "against";
  seq: number;
  passage_id: string;
  /** From the book. */
  quote: string;
  page: Said;
};

/** One of the two books in a comparison. */
export type ComparedBook = {
  book_id: string;
  book_title: string;
  /** Nothing after this passage was looked at. */
  up_to_seq: number;
  places: { passage_id: string; seq: number; chapter_title: string; text: string }[];
  /** Null when Mitro may not look at the words of the reader. */
  words: UsedMemory[] | null;
};

export type Answer = {
  question_event_id: string;
  explanation_event_id: string;
  status: AnswerStatus;
  kind: AnswerKind;
  answer: string;
  answer_language: Language;
  citations: Citation[];
  memories: UsedMemory[];
};

export type Transcript = {
  transcript_event_id: string;
  transcript: string;
  detected_language: Language | null;
};

export type ReadingSession = {
  id: string;
  book_id: string;
  book_title: string;
  started_at: string;
  last_activity_at: string;
  ended_at: string | null;
  start_chapter: string | null;
  end_chapter: string | null;
  start_seq: number;
  end_seq: number;
  without_memory: boolean;
  questions: number;
  highlights: number;
};

export type PastQuestion = {
  event_id: string;
  created_at: string;
  book_id: string;
  book_title: string;
  question: {
    question: string;
    selection: string | null;
    input_mode: "text" | "voice";
    preset: "explain" | "translate" | null;
    answer_language: Language;
    /** The last passage that the answer could use. */
    furthest_seq: number;
  };
  explanation_event_id: string | null;
  explanation: {
    status: AnswerStatus;
    kind: AnswerKind;
    answer: string;
    answer_language: Language;
    citations: Citation[];
  } | null;
  memories: UsedMemory[];
};

export type Statement = {
  event_id: string;
  created_at: string;
  book_id: string | null;
  book_title: string | null;
  payload: {
    text?: string;
    preference?: string;
    value?: string;
    scope?: Exclude<Scope, "all"> | null;
  };
};

/** Where a wish about the answers counts. */
export type Scope = "session" | "book" | "all";

/** A wish that ends with the open session. It is never a memory. */
export type SessionWish = { event_id: string; text: string; created_at: string };

export type History = {
  sessions: ReadingSession[];
  questions: PastQuestion[];
  reflections: Statement[];
  preferences: Statement[];
  highlights: Highlight[];
  /** The start of the next page. Null when nothing is older. */
  next: string | null;
};

export type MemoryKind = "episodic" | "semantic" | "preference";

/** One thing that the reader did, as the proof of a memory. */
export type Evidence = {
  event_id: string;
  type:
    | "QUESTION_ASKED"
    | "REFLECTION_RECORDED"
    | "ANNOTATION_CREATED"
    | "PASSAGE_HIGHLIGHTED"
    | "PREFERENCE_STATED"
    | "MEMORY_CORRECTED";
  created_at: string;
  words: string | null;
  about: string | null;
  book_id: string | null;
  book_title: string | null;
  seq: number | null;
  chapter_title: string | null;
};

export type Memory = {
  id: string;
  kind: MemoryKind;
  text: string;
  status: "active" | "superseded" | "retracted";
  book_id: string | null;
  book_title: string | null;
  supersedes_id: string | null;
  /** The reader wrote the version that took its place. */
  corrected: boolean;
  /** Its place among the pinned wishes, 1 to 3. Null when it is not pinned. */
  pin: number | null;
  /** A wish for one book that the reader lets count in every book now. */
  wider?: boolean;
  /** The exact words of a note or a reflection. The reader saved them. */
  saved: boolean;
  created_at: string;
  updated_at: string;
  evidence: Evidence[];
};

/** How the reader says that two pages belong together. */
export type Relation = "same" | "different" | "own";

/** A link that the reader made between two pages of the journal. */
export type MemoryLink = {
  id: string;
  relation: Relation;
  /** The words of the reader for it, only for "own". */
  name: string | null;
  created_at: string;
  one: Memory;
  two: Memory;
};

/** One version of a memory, with only the words that are new in it. */
export type Version = {
  id: string;
  status: Memory["status"];
  change: "first" | "changed" | "corrected" | "kept" | "wider";
  words: Evidence[];
  /** The sentence of Mitro. Null when the words say it, or when the reader corrected it. */
  understood: string | null;
  mistaken: boolean;
  /** When Mitro read the words. Their own date is in `words`. */
  processed_at: string;
  closed_at: string | null;
};

/** One spoken part of a briefing, with the proof behind it. A question has none: it is Mitro's. */
export type BriefingPart =
  | { kind: "place"; text: string; evidence: { chapter_title: string; seq: number } }
  | { kind: "scene"; text: string; evidence: { quotes: { seq: number; quote: string }[] } }
  | { kind: "line"; text: string; evidence: { quotes: { seq: number; quote: string }[] } }
  | { kind: "memory"; text: string; evidence: { memory_id: string } }
  | {
      kind: "progress";
      text: string;
      evidence: { chapter: number; chapters: number; percent: number };
    }
  | { kind: "question"; text: string; evidence: null }
  | {
      kind: "plan";
      text: string;
      evidence: { minutes: number; words_left: number; asked: boolean };
    }
  // Only in a briefing that was made before the plan.
  | { kind: "time"; text: string; evidence: { words: number; minutes: number } };

export type Briefing = {
  id: string;
  book_id: string;
  book_title: string;
  language: Language;
  current_seq: number;
  created_at: string;
  audio_seconds: number | null;
  parts: BriefingPart[];
  /** "available": Mitro can still write the story part for this place, when the reader asks. */
  story: "ready" | "available" | "none";
};

export type Plan = {
  book_id: string;
  minutes: number;
  from_seq: number;
  to_seq: number;
  words: number;
  ends_chapter: boolean;
  chapter_title: string;
};

export type ConnectionSide = {
  book_id: string;
  book_title: string;
  chapter_title: string;
  seq: number;
  quote: string;
};

export type Connection = {
  id: string;
  /** What Mitro thinks the passages share, in fixed words. Neither book says it. Null: an old link. */
  explanation: string | null;
  /** A sentence about the reader's own words, proved by `memory_id`. */
  note: string | null;
  memory_id: string | null;
  language: Language;
  created_at: string;
  a: ConnectionSide;
  b: ConnectionSide;
};

export type Today = {
  book: { id: string; title: string } | null;
  briefing: Briefing | null;
  /** The reader hid the briefing of this book for today. */
  hidden: boolean;
  plan: Plan | null;
  week: { days: boolean[]; minutes: number };
  connections: Connection[];
};

/** The story up to the furthest page. `more`: some chapters are not written yet. */
export type Recap = {
  book_id: string;
  book_title: string;
  language: Language;
  chapters: {
    chapter: number;
    title: string;
    text: string;
    quotes: { seq: number; quote: string }[];
  }[];
  more: boolean;
};

export type Reply =
  | { kind: "recap"; text: string; recap: Recap }
  | { kind: "plan"; text: string; plan: Plan }
  | { kind: "answer"; text: string; answer: Answer }
  | { kind: "noted" | "paused" | "quiet" | "resumed" | "help"; text: string };

export type CompanionSettings = {
  push_enabled: boolean;
  brief_at: string;
  timezone: string;
  daily_minutes: number;
  words_per_minute: number;
  /** Books to finish in this calendar year. 0 is no goal. */
  yearly_books: number;
  answer_language: Language;
  /** The first day on which a message may come again, or null when there is no pause. */
  paused_until: string | null;
  /** Mitro looks for connections in the notes of the reader after they leave. */
  dreams_enabled: boolean;
  telegram: { available: boolean; linked: boolean };
};

export type Milestone = {
  kind: "streak" | "books" | "hours";
  count: number;
  /** How far the reader is, at most `count`. */
  now: number;
  /** The local day on which it was reached, or null. */
  reached_on: string | null;
};

/** `GET /companion/habits`: counted again from the sessions at each request. */
export type Habits = {
  today: string;
  streak: {
    current: number;
    longest: number;
    read_today: boolean;
    /** The streak ends at midnight unless the reader reads, or a freeze covers the day. */
    at_risk: boolean;
    freezes: number;
    freezes_most: number;
    freeze_every: number;
    /** Days of the last week that a freeze covered. */
    frozen: string[];
  };
  goal: { minutes: number; goal: number };
  year: { year: number; finished: number; goal: number };
  milestones: Milestone[];
};
