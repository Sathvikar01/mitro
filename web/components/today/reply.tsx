"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useRef, useState } from "react";

import { AnswerView } from "@/components/reader/answer-view";
import { Button, buttonVariants } from "@/components/ui/button";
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
import { placeIn, planText } from "@/lib/today";
import type { Language, Reply } from "@/lib/types";

/** The server cuts a longer question. The field stops typed words here, but not spoken ones. */
const MAX_LENGTH = 600;

/** One reply to the briefing: the time for today, a question, or a thought. It is not a chat. */
export function ReplyToBriefing({
  bookId,
  language,
  onPlan,
}: {
  bookId: string;
  language: Language | undefined;
  onPlan: () => void;
}) {
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [reply, setReply] = useState<Reply | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  // The same words keep their key, so that a second try after a lost answer counts once.
  const last = useRef<{ text: string; key: string } | null>(null);

  const voice = useVoice({ bookId, field, onWords: setText, onStart: () => setProblem(null) });
  const { heard } = voice;

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    const words = text.trim();
    if (words.length < 2) {
      setProblem("Type or say something first.");
      return;
    }
    if (words.length > MAX_LENGTH) {
      setProblem(`This is longer than ${MAX_LENGTH} characters. Make it a little shorter.`);
      return;
    }
    if (last.current?.text !== words) last.current = { text: words, key: crypto.randomUUID() };
    setProblem(null);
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
      setProblem(messageOf(error));
    }
    setSending(false);
  }

  const speaking = voice.recording || voice.writing;
  return (
    <section className="grid gap-x-16 gap-y-6 pt-20 lg:grid-cols-[minmax(0,1fr)_minmax(0,36rem)] lg:pt-28">
      <div>
        <h3 className="display text-title">
          <label htmlFor="reply">Tell Mitro about today</label>
        </h3>
        <p id="reply-help" className="text-soft mt-3 max-w-[40ch] text-pretty">
          Say how much time you have, ask about the book, or leave a thought. For example: “I only
          have ten minutes today”.
        </p>
      </div>
      <div className="min-w-0">
        <form onSubmit={submit}>
          {speaking ? (
            <VoiceStage voice={voice} />
          ) : (
            <>
              <Textarea
                id="reply"
                ref={field}
                value={text}
                rows={3}
                maxLength={MAX_LENGTH}
                aria-describedby="reply-help"
                placeholder="In Kannada, Hindi or English"
                disabled={sending}
                onChange={(event) => setText(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    void submit();
                  }
                }}
              />
              {!sending && <Heard voice={voice} />}
              <div className="mt-3 flex gap-3">
                <SpeakButton voice={voice} disabled={sending} />
                <Button type="submit" className="flex-1 sm:flex-none" disabled={sending}>
                  Send
                </Button>
              </div>
            </>
          )}
        </form>
        <div aria-live="polite">
          {sending && (
            <div className="mt-6">
              <p className="text-voice">Mitro thinks…</p>
              <Waterline className="mt-2" line={{ mode: "thinking" }} />
            </div>
          )}
          <VoiceProblem message={problem} voice={voice} />
          {reply && !sending && <Result reply={reply} bookId={bookId} language={language} />}
        </div>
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
        <p className="text-soft text-small mt-4">Written by AI. It can be wrong.</p>
      </div>
    );
  }
  return (
    <div className="mt-5">
      <p lang={language} className="font-book text-voice text-xl leading-relaxed">
        {reply.text}
      </p>
      {reply.kind === "plan" && (
        <>
          <p className="text-soft text-small mt-1">
            {planText(reply.plan)}. The page shows a line at your stop.
          </p>
          <Link
            href={placeIn(reply.plan.book_id)}
            className={buttonVariants({ className: "mt-4" })}
          >
            Start reading
          </Link>
        </>
      )}
      {reply.kind === "paused" && (
        <Link href="/settings" className="link mt-2 inline-block">
          Change this in Settings
        </Link>
      )}
    </div>
  );
}
