export type Language = "en" | "kn" | "hi";
export type Movement = "read" | "jump" | "marked_read";

export type Profile = {
  id: string;
  display_name: string | null;
  answer_language: Language;
  is_synthetic: boolean;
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
  kind: "heading" | "paragraph" | "verse" | "break";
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
export type AnswerStatus = "answered" | "not_in_text" | "declined_spoiler";
export type AnswerKind = "explanation" | "translation";

export type Answer = {
  question_event_id: string;
  explanation_event_id: string;
  status: AnswerStatus;
  kind: AnswerKind;
  answer: string;
  answer_language: Language;
  citations: Citation[];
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
  };
  explanation_event_id: string | null;
  explanation: {
    status: AnswerStatus;
    kind: AnswerKind;
    answer: string;
    answer_language: Language;
    citations: Citation[];
  } | null;
};

export type Statement = {
  event_id: string;
  created_at: string;
  book_id: string | null;
  book_title: string | null;
  payload: { text?: string; preference?: string; value?: string };
};

export type History = {
  sessions: ReadingSession[];
  questions: PastQuestion[];
  reflections: Statement[];
  preferences: Statement[];
  highlights: Highlight[];
};
