"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useRef, useState } from "react";

import { AnswerView } from "@/components/reader/answer-view";
import { Chapters } from "@/components/today/story";
import { Button, buttonVariants } from "@/components/ui/button";
import { Refusal } from "@/components/ui/refusal";
import { Textarea } from "@/components/ui/textarea";
import {
  Heard,
  SpeakButton,
  useVoice,
  VoiceProblem,
  VoiceStage,
} from "@/components/voice/recorder";
import { Waterline } from "@/components/voice/waterline";
import { send } from "@/lib/api";
import { briefingWords } from "@/lib/briefing-words";
import { placeIn, planText } from "@/lib/today";
import type { Language, Reply } from "@/lib/types";
import { useWords } from "@/lib/words";
import { SHARED, TODAY } from "@/lib/words/pages";

/**
 * One reply to the briefing: the time for today, a question, or a thought. It is not a chat. It is
 * one line until the reader comes to it.
 */
export function ReplyToBriefing({
  bookId,
  language,
  onPlan,
}: {
  bookId: string;
  language: Language | undefined;
  onPlan: () => void;
}) {
  const { t, lang } = useWords(TODAY);
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [reply, setReply] = useState<Reply | null>(null);
  const [empty, setEmpty] = useState(false);
  const [problem, setProblem] = useState<unknown>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  // The same words keep their key, so that a second try after a lost answer counts once.
  const last = useRef<{ text: string; key: string } | null>(null);

  function clear() {
    setEmpty(false);
    setProblem(null);
  }
  const voice = useVoice({ bookId, field, onWords: setText, onStart: clear });
  const { heard } = voice;

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    const words = text.trim();
    if (words.length < 2) {
      setEmpty(true);
      return;
    }
    if (last.current?.text !== words) last.current = { text: words, key: crypto.randomUUID() };
    clear();
    voice.settle();
    setSending(true);
    try {
      const result = await send<Reply>("POST", "/companion/replies", {
        body: {
          text: words,
          book_id: bookId,
          input_mode: heard ? "voice" : "text",
          ...(heard && { transcript_event_id: heard.transcript_event_id }),
          idempotency_key: last.current.key,
        },
      });
      setReply(result);
      setText("");
      voice.forget();
      last.current = null;
      if (result.kind === "plan") onPlan();
    } catch (error) {
      setProblem(error);
    }
    setSending(false);
  }

  const speaking = voice.recording || voice.writing;
  return (
    <section lang={lang} className="py-3">
      <form onSubmit={submit}>
        {speaking ? (
          <VoiceStage voice={voice} />
        ) : (
          <>
            <label htmlFor="reply" className="sr-only">
              {t.tell}
            </label>
            <Textarea
              id="reply"
              ref={field}
              value={text}
              rows={open ? 3 : 1}
              maxLength={600}
              aria-describedby="reply-help"
              placeholder={t.tell}
              disabled={sending}
              className={open ? undefined : "min-h-12"}
              onFocus={() => setOpen(true)}
              onChange={(event) => setText(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  void submit();
                }
              }}
            />
            <p id="reply-help" className={open ? "text-soft mt-2 text-sm" : "sr-only"}>
              {t.tellHelp}
            </p>
            {!sending && <Heard voice={voice} />}
            {open && (
              <div className="mt-3 flex gap-3">
                <SpeakButton voice={voice} disabled={sending} />
                <Button type="submit" className="flex-1 sm:flex-none" disabled={sending}>
                  {t.send}
                </Button>
              </div>
            )}
          </>
        )}
      </form>
      <div aria-live="polite">
        {sending && (
          <div className="mt-6">
            <p className="text-voice">{t.thinking}</p>
            <Waterline className="mt-2" line={{ mode: "thinking" }} />
          </div>
        )}
        <Refusal error={problem} className="mt-3" />
        {!problem && <VoiceProblem message={empty ? t.tellEmpty : null} voice={voice} />}
        {reply && !sending && <Result reply={reply} bookId={bookId} language={language} />}
      </div>
    </section>
  );
}

function Result({
  reply,
  bookId,
  language,
}: {
  reply: Reply;
  bookId: string;
  language: Language | undefined;
}) {
  const router = useRouter();
  const { t, lang } = useWords(TODAY);
  const { t: shared } = useWords(SHARED);
  if (reply.kind === "answer") {
    const { answer } = reply;
    return (
      <div className="mt-5">
        <AnswerView
          key={answer.explanation_event_id}
          onCitation={(citation) => router.push(placeIn(bookId, citation.seq))}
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
        <p className="text-soft mt-4 text-sm">{briefingWords(lang).byAi}</p>
      </div>
    );
  }
  if (reply.kind === "recap") return <Chapters recap={reply.recap} />;
  return (
    <div className="mt-5">
      <p lang={language} className="font-book text-voice text-lead whitespace-pre-line">
        {reply.text}
      </p>
      {reply.kind === "plan" && (
        <>
          <p className="text-soft text-small mt-1">
            {planText(reply.plan, lang)}. {t.stopLine}
          </p>
          <Link
            href={placeIn(reply.plan.book_id)}
            className={buttonVariants({ className: "mt-4" })}
          >
            {shared.start}
          </Link>
        </>
      )}
      {["paused", "quiet", "resumed"].includes(reply.kind) && (
        <Link href="/settings" className="link tap mt-2 inline-block">
          {t.inSettings}
        </Link>
      )}
    </div>
  );
}
