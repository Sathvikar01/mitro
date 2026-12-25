"use client";

import { LoaderCircle, Mic, Square } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useCallback, useRef, useState } from "react";

import { AnswerView } from "@/components/reader/answer-view";
import { Button, buttonVariants } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { messageOf, send } from "@/lib/api";
import { placeIn, planText } from "@/lib/today";
import { transcribe } from "@/lib/transcribe";
import type { Language, Reply, Transcript } from "@/lib/types";
import { MAX_SECONDS, type Recording, useRecorder } from "@/lib/use-recorder";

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
  const [heard, setHeard] = useState<Transcript | null>(null);
  const [stage, setStage] = useState<"ready" | "listening" | "sending">("ready");
  const [reply, setReply] = useState<Reply | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  // The same words keep their key, so that a second try after a lost answer counts once.
  const last = useRef<{ text: string; key: string } | null>(null);

  const hear = useCallback(
    async (recording: Recording) => {
      setStage("listening");
      try {
        const result = await transcribe(bookId, recording);
        setHeard(result);
        setText(result.transcript);
      } catch (error) {
        setProblem(messageOf(error));
      }
      setStage("ready");
      requestAnimationFrame(() => field.current?.focus());
    },
    [bookId],
  );
  const recorder = useRecorder(hear);
  const recording = recorder.state === "recording";

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    const words = text.trim();
    if (words.length < 2) {
      setProblem("Type or say something first.");
      return;
    }
    if (last.current?.text !== words) last.current = { text: words, key: crypto.randomUUID() };
    setProblem(null);
    setStage("sending");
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
      setHeard(null);
      last.current = null;
      if (result.kind === "plan") onPlan();
    } catch (error) {
      setProblem(messageOf(error));
    }
    setStage("ready");
  }

  const busy = stage !== "ready";
  return (
    <div className="border-rule mt-8 border-t pt-6">
      <form onSubmit={submit} className="max-w-[38rem]">
        <label htmlFor="reply" className="text-lg">
          Tell Serene about today
        </label>
        <p id="reply-help" className="text-ink-soft mt-1 text-[0.9375rem]">
          Say how much time you have, ask about the book, or leave a thought. For example: “I only
          have ten minutes today”.
        </p>
        <Textarea
          id="reply"
          ref={field}
          value={text}
          rows={2}
          maxLength={600}
          aria-describedby="reply-help"
          placeholder={recording ? "Listening…" : "In Kannada, Hindi or English"}
          disabled={recording || busy}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              void submit();
            }
          }}
          className="mt-3 min-h-16 text-base md:text-base"
        />
        {heard && !recording && stage === "ready" && (
          <p className="text-ink-soft mt-2 text-[0.9375rem]">
            This is what Serene heard. Correct it if a word is wrong, then send it.
          </p>
        )}
        <div className="mt-3 flex gap-2">
          {recording ? (
            <Button
              type="button"
              variant="destructive"
              className="h-11 flex-1 text-base tabular-nums sm:flex-none sm:px-5"
              onClick={recorder.stop}
            >
              <Square />
              Stop, {MAX_SECONDS - recorder.seconds} s left
            </Button>
          ) : (
            <Button
              type="button"
              variant="secondary"
              className="h-11 flex-1 text-base sm:flex-none sm:px-5"
              disabled={recorder.state === "starting" || busy}
              onClick={() => {
                setProblem(null);
                void recorder.start();
              }}
            >
              {stage === "listening" ? <LoaderCircle className="animate-spin" /> : <Mic />}
              {stage === "listening" ? "Writing it down…" : heard ? "Speak again" : "Speak"}
            </Button>
          )}
          <Button
            type="submit"
            variant="outline"
            className="h-11 flex-1 text-base sm:flex-none sm:px-5"
            disabled={recording || busy}
          >
            Send
          </Button>
        </div>
      </form>
      <div aria-live="polite" className="max-w-[38rem]">
        {stage === "sending" && (
          <p className="text-peacock mt-4 flex items-center gap-2">
            <LoaderCircle className="size-4 animate-spin" aria-hidden />
            One moment…
          </p>
        )}
        {(problem ?? recorder.problem) && (
          <p role="alert" className="text-madder mt-3">
            {problem ?? recorder.problem}
          </p>
        )}
        {reply && stage !== "sending" && (
          <Result reply={reply} bookId={bookId} language={language} />
        )}
      </div>
    </div>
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
        <p className="text-ink-soft mt-4 text-[0.9375rem]">Written by AI. It can be wrong.</p>
      </div>
    );
  }
  return (
    <div className="mt-5">
      <p lang={language} className="font-book text-peacock text-[1.1875rem] leading-relaxed">
        {reply.text}
      </p>
      {reply.kind === "plan" && (
        <>
          <p className="text-ink-soft mt-1 text-[0.9375rem]">
            {planText(reply.plan)}. The page shows a line at your stop.
          </p>
          <Link
            href={placeIn(reply.plan.book_id)}
            className={buttonVariants({ size: "lg", className: "mt-3 h-11 px-5 text-base" })}
          >
            Start reading
          </Link>
        </>
      )}
      {reply.kind === "paused" && (
        <Link href="/settings" className="mt-1 inline-block underline underline-offset-4">
          Change this in Settings
        </Link>
      )}
    </div>
  );
}
