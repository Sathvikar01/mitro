"use client";

import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import useSWR from "swr";

import { CloseIcon, DownIcon } from "@/components/icons";
import { KeepGuest } from "@/components/keep-guest";
import { LanguageChoice } from "@/components/language-choice";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import {
  Heard,
  SpeakButton,
  useVoice,
  VoiceProblem,
  VoiceStage,
} from "@/components/voice/recorder";
import { Waterline } from "@/components/voice/waterline";
import { messageOf, send } from "@/lib/api";
import { LANGUAGES, languageOf } from "@/lib/languages";
import { RetryKey } from "@/lib/retry-key";
import { useMedia } from "@/lib/stored";
import type { Answer, Citation, Language, PickedText, Profile } from "@/lib/types";
import { fill, useWords } from "@/lib/words";
import { READER } from "@/lib/words/reader";

import { AnswerView } from "./answer-view";
import { CompareBooks } from "./compare-books";
import { needsAccount } from "./limit";

export type Preset = "explain" | "translate";

/** How much of the book the answer can use. */
type Reach = {
  /** The passage of the question. */
  seq: number;
  furthest: number;
  /** The chapter of `seq`. */
  here: string;
  /** The chapter that the reader has read up to, or null after the whole book. */
  read: string | null;
  /** The reader wants answers "only up to here" when they go back in this book. */
  only: boolean;
  onOnly: (only: boolean) => void;
  onRead: () => void;
};

type Props = {
  bookId: string;
  sessionId: string | null;
  /** Ends when the server knows the place of the reader. */
  settle: () => Promise<void>;
  picked: PickedText | null;
  /** The person or place in the selected words. */
  name: string | null;
  preset: Preset | null;
  reach: Reach;
  /** The answer in the panel, or null when the reader starts another question. */
  onAnswer: (explanationId: string | null) => void;
  onCitation: (citation: Pick<Citation, "seq">) => void;
  onClose: () => void;
};

/** The names of the questions in the word table. A tap on one asks it at once. */
const PRESET_TEXT = { explain: "explainThis", translate: "translateThis" } as const;
const ABOUT_WORDS = ["meaning", "simple", "why"] as const;
/** About a name: a reader who comes back after days forgets who it was. */
const ABOUT_NAME = ["whoIs", "didSoFar", "why"] as const;
const ABOUT_BOOK = ["soFar", "who", "lastPage"] as const;

type Asked = { text: string; voice: boolean };
type Failed = { question: Asked; use: Preset | null; into: Language };
/** What was asked last. `here` means that the answer used the book only up to that place. */
type Last = { use: Preset | null; into: Language; here: string | null };

/** One question about the book, by voice or typing, and its answer. It is not a chat. */
export function Companion(props: Props) {
  const { bookId, sessionId, settle, picked, name, preset, reach } = props;
  const { onAnswer, onCitation, onClose } = props;
  const { data: me } = useSWR<Profile>("/me");
  const language = me?.answer_language ?? "en";
  const { t, lang } = useWords(READER);
  const phone = !useMedia("(min-width: 48rem)"); // The panel comes from below.
  // Without a keyboard, the focus in the field opens one that covers the panel.
  const touch = useMedia("(pointer: coarse)");
  const [text, setText] = useState("");
  const [stage, setStage] = useState<"compose" | "asking" | "answered">("compose");
  const [asked, setAsked] = useState<Asked | null>(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [limited, setLimited] = useState(false);
  // A question of one tap has no words in the field, so a second try needs its own button.
  const [failed, setFailed] = useState<Failed | null>(null);
  const [last, setLast] = useState<Last | null>(null);
  const keys = useRef(new RetryKey());
  const busy = useRef(false);
  const field = useRef<HTMLTextAreaElement>(null);
  const voice = useVoice({
    bookId,
    sessionId,
    field,
    onWords: setText,
    onStart: () => report(null),
  });
  const { heard } = voice;
  const pickLanguage = preset === "translate" && language === "en";

  function report(message: string | null, again: Failed | null = null) {
    setProblem(message);
    setLimited(false);
    setFailed(again);
  }

  async function ask(question: Asked, use: Preset | null, into: Language, only = reach.only) {
    if (busy.current) return; // Each question costs. A double tap is one question.
    busy.current = true;
    const upTo = only && reach.seq < reach.furthest ? reach.seq : null;
    report(null);
    voice.settle();
    setAsked(question);
    setLast({ use, into, here: upTo === null ? null : reach.here });
    setStage("asking");
    const content = {
      question: question.text,
      answer_language: into,
      input_mode: question.voice ? "voice" : "text",
      selections: picked?.selections ?? [],
      preset: use,
      up_to_seq: upTo,
      transcript_event_id: question.voice ? heard?.transcript_event_id : null,
    };
    try {
      await settle();
      const reply = await send<Answer>("POST", `/books/${bookId}/questions`, {
        body: { ...content, session_id: sessionId, idempotency_key: keys.current.for(content) },
      });
      keys.current.done();
      setAnswer(reply);
      setStage("answered");
      onAnswer(reply.explanation_event_id);
    } catch (error) {
      const inField = question.text === text.trim();
      const account = needsAccount(error);
      report(messageOf(error), inField || account ? null : { question, use, into });
      setLimited(account);
      setStage("compose");
    } finally {
      busy.current = false;
    }
  }

  // Explain and Translate need no typing, so they start when the panel opens.
  const autoAsk = useRef(() => {});
  useEffect(() => {
    autoAsk.current = () => {
      if (preset && me && !pickLanguage && stage === "compose" && !asked) {
        void ask({ text: t[PRESET_TEXT[preset]], voice: false }, preset, language);
      }
    };
  });
  useEffect(() => {
    const timer = setTimeout(() => autoAsk.current(), 0);
    return () => clearTimeout(timer);
  }, [me]);

  const speaking = voice.recording || voice.writing;
  const empty = text.trim() === "";
  const submit = () => {
    const question = text.trim();
    if (question.length < 2) {
      report(t.typeFirst);
      return;
    }
    void ask({ text: question, voice: heard !== null }, null, language);
  };

  // The voice is the first way to ask. As soon as there are words, sending them is.
  const speak = (
    <SpeakButton
      key="speak"
      voice={voice}
      main={empty}
      className={`text-lead h-14 w-full ${phone ? "sticky bottom-3 z-1 shadow-(--lift)" : ""} ${phone && !empty ? "bg-leaf" : ""}`}
    />
  );
  const typing = (
    <div key="typing">
      <div className="flex items-end gap-2">
        <Textarea
          ref={field}
          value={text}
          autoFocus={!touch && (!preset || !!asked)}
          maxLength={600}
          rows={2}
          aria-label={t.question}
          placeholder={t.holder}
          className="min-h-12 flex-1"
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              submit();
            }
          }}
        />
        <Button
          type="submit"
          variant={empty ? "outline" : "default"}
          className="h-12 px-4"
          disabled={!me}
        >
          {t.askShort}
        </Button>
      </div>
      <Heard voice={voice} />
    </div>
  );
  const taps = empty && (
    <div key="taps">
      <p className="text-soft text-small mb-1.5">{t.orTap}</p>
      <ul className="space-y-1.5">
        {(name ? ABOUT_NAME : picked ? ABOUT_WORDS : ABOUT_BOOK).map((tap) => (
          <li key={tap}>
            <button
              type="button"
              disabled={!me}
              onClick={() =>
                ask({ text: fill(t[tap], { name: name ?? "" }), voice: false }, null, language)
              }
              className="bg-wash hover:bg-mark min-h-11 w-full rounded-lg px-3 py-2 text-left transition-colors disabled:opacity-55"
            >
              {fill(t[tap], { name: name ?? "" })}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
  const limits = (
    <div key="limits">
      <AnswerLanguage language={language} sessionId={sessionId} />
      <ReachChoice reach={reach} marked={picked !== null} />
    </div>
  );
  // On a phone the thumb is at the bottom, so the page and the keyboard have that order there.
  const fromAbove = [speak, typing, taps, limits];
  const fromBelow = [taps, limits, typing, speak];

  return (
    <section
      lang={lang}
      aria-label={t.ask}
      className="bg-leaf border-rule min-[70rem]:rise p-5 sm:p-6 min-[70rem]:rounded-xl min-[70rem]:border min-[70rem]:shadow-(--lift)"
    >
      <div className="flex items-start gap-3">
        {picked ? (
          <blockquote
            lang="en"
            className={`font-book flex-1 ${stage === "answered" ? "line-clamp-2" : "line-clamp-3"}`}
          >
            <span className="mark" data-pending="true">
              {picked.quote}
            </span>
          </blockquote>
        ) : (
          <div className="flex-1">
            <h2 className="display text-title">{t.ask}</h2>
            {reach.seq <= reach.furthest && stage === "compose" && (
              <p className="text-soft mt-1 text-sm">{t.onlyRead}</p>
            )}
          </div>
        )}
        <Button
          variant="ghost"
          size="icon"
          aria-label={t.close}
          className="-mt-2 -mr-3"
          onClick={onClose}
        >
          <CloseIcon />
        </Button>
      </div>

      {reach.seq > reach.furthest && !picked && stage === "compose" && (
        <div className="bg-wash mt-4 rounded-lg p-4">
          <p className="text-pretty">{fill(t.jumped, { chapter: reach.read ?? "" })}</p>
          <Button
            variant="outline"
            className="mt-3 h-auto min-h-11 py-2 whitespace-normal"
            onClick={reach.onRead}
          >
            {t.haveRead}
          </Button>
        </div>
      )}

      {asked && stage !== "compose" && (
        <p lang={languageOf(asked.text)} className="mt-4 font-medium">
          {asked.text}
        </p>
      )}

      {stage === "compose" && pickLanguage && !asked && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <p className="w-full">{t.translateInto}</p>
          {/* The language of the answers comes first. */}
          {LANGUAGES.filter((l) => l.id !== "en")
            .sort((a, b) => +(b.id === me?.answer_language) - +(a.id === me?.answer_language))
            .map((l) => (
              <Button
                key={l.id}
                variant="outline"
                onClick={() => ask({ text: t[PRESET_TEXT.translate], voice: false }, preset, l.id)}
              >
                <span lang={l.id}>{l.own}</span>
              </Button>
            ))}
        </div>
      )}

      {stage === "compose" && !(pickLanguage && !asked) && (
        <form
          className="mt-5 flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault();
            submit();
          }}
        >
          {speaking ? <VoiceStage voice={voice} /> : phone ? fromBelow : fromAbove}
        </form>
      )}
      {/* Outside of the form: its own question must not ask this one. */}
      {stage === "compose" && !preset && !speaking && (
        <CompareBooks
          bookId={bookId}
          upTo={reach.only && reach.seq < reach.furthest ? reach.seq : null}
          question={text}
          onPlace={(seq) => onCitation({ seq })}
        />
      )}

      <div aria-live="polite">
        {stage === "asking" && (
          <div className="mt-5">
            <p className="text-voice">{last?.here ? t.readingHere : t.reading}</p>
            <Waterline className="mt-3" line={{ mode: "thinking" }} />
          </div>
        )}
        <VoiceProblem message={problem} limited={limited} voice={voice} />
        {failed && (
          <Button
            variant="outline"
            className="mt-2"
            onClick={() => ask(failed.question, failed.use, failed.into)}
          >
            {t.again}
          </Button>
        )}
        {stage === "answered" && answer && (
          <div className="mt-3">
            <AnswerView
              autoPlay={asked?.voice}
              onCitation={onCitation}
              shown={{
                id: answer.explanation_event_id,
                status: answer.status,
                kind: answer.kind,
                answer: answer.answer,
                language: answer.answer_language,
                citations: answer.citations,
                memories: answer.memories,
              }}
            />
            {last?.here && asked && (
              <p className="text-soft text-small mt-4 text-pretty">
                {fill(t.usedOnly, { chapter: last.here })}{" "}
                <button
                  type="button"
                  className="link tap"
                  onClick={() => ask(asked, last.use, last.into, false)}
                >
                  {t.askAll}
                </button>
              </p>
            )}
            <div className="mt-5 flex flex-wrap items-center justify-between gap-2">
              <Button
                variant="outline"
                onClick={() => {
                  setText("");
                  voice.forget();
                  setAnswer(null);
                  onAnswer(null);
                  setAsked({ text: "", voice: false });
                  setStage("compose");
                }}
              >
                {t.another}
              </Button>
              <p className="text-soft text-small">{t.byAi}</p>
            </div>
          </div>
        )}
      </div>
      {stage === "answered" && <KeepGuest className="mt-5" />}
    </section>
  );
}

/** One line says the language of the answer. The choice opens only for a reader who wants it. */
function AnswerLanguage({
  language,
  sessionId,
}: {
  language: Language;
  sessionId: string | null;
}): ReactNode {
  const { t } = useWords(READER);
  const [open, setOpen] = useState(false);
  const choice = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (open) choice.current?.querySelector("select")?.focus();
  }, [open]);
  const own = LANGUAGES.find(({ id }) => id === language)!.own;
  return (
    <div className="text-small">
      <p className="flex flex-wrap items-center gap-x-3">
        <span className="text-soft">{fill(t.answersIn, { language: own })}</span>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="text-voice flex min-h-11 items-center gap-1 font-medium underline-offset-4 hover:underline"
        >
          {t.change}
          <DownIcon
            className={`size-4 transition-[rotate] duration-200 ${open ? "rotate-180" : ""}`}
          />
        </button>
      </p>
      {open && (
        <div ref={choice} className="mb-2">
          <LanguageChoice legend={t.answerIn} legendClassName="sr-only" sessionId={sessionId} />
        </div>
      )}
    </div>
  );
}

/** The limit of the next answer. A reader who went back can keep the later pages out of it. */
function ReachChoice({ reach, marked }: { reach: Reach; marked: boolean }) {
  const name = useId();
  const { t } = useWords(READER);
  const { seq, furthest, here, read, only, onOnly } = reach;
  if (seq > furthest && !marked) return null; // The notice about the jump says it.
  if (seq >= furthest) {
    return (
      <p className="text-soft text-small mt-1 text-pretty">
        {read ? fill(t.usesUpTo, { chapter: read }) : t.usesAll}
      </p>
    );
  }
  const options = [
    {
      only: false,
      title: t.allRead,
      what: read ? fill(t.upTo, { chapter: read }) : t.wholeBook,
    },
    {
      only: true,
      title: marked ? t.onlyWords : t.onlyHere,
      what: fill(t.placeIn, { chapter: here }),
    },
  ];
  return (
    <fieldset className="mt-3">
      <legend className="text-soft text-small mb-1.5">{t.answerFrom}</legend>
      <div className="grid gap-2">
        {options.map((option) => (
          <label
            key={option.title}
            className="border-rule has-checked:border-voice has-checked:bg-wash has-focus-visible:outline-ring flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border px-4 py-2 transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
          >
            <input
              type="radio"
              name={name}
              className="accent-voice size-4 shrink-0"
              checked={only === option.only}
              onChange={() => onOnly(option.only)}
            />
            <span className="min-w-0">
              <span className="block">{option.title}</span>
              <span className="text-soft text-small block truncate">{option.what}</span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}
