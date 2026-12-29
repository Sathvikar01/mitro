"use client";

import { useRef, useState } from "react";

import { KeepWords } from "@/components/keep-words";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { messageOf, send } from "@/lib/api";
import { RetryKey } from "@/lib/retry-key";
import { useWords } from "@/lib/words";
import { READER } from "@/lib/words/reader";

import { AccountLink } from "./account-link";
import { needsAccount } from "./limit";

/** The reader's own words. They are stored as the reader's statement, never as Mitro's. */
export function Reflection(props: {
  bookId: string;
  passageId: string;
  sessionId: string | null;
  /** Where the words stand. Null while the reader reads without memory. */
  keepFor: { book: string; chapter: string } | null;
}) {
  const [text, setText] = useState("");
  const [state, setState] = useState<"writing" | "saving" | "saved">("writing");
  const [event, setEvent] = useState("");
  const [problem, setProblem] = useState<{ why: string; account: boolean } | null>(null);
  const keys = useRef(new RetryKey());
  const { t, lang } = useWords(READER);

  async function save() {
    setState("saving");
    setProblem(null);
    const statement = { event_type: "REFLECTION_RECORDED", text: text.trim() };
    try {
      const { event_id } = await send<{ event_id: string }>("POST", "/statements", {
        body: {
          statement,
          book_id: props.bookId,
          passage_id: props.passageId,
          session_id: props.sessionId,
          idempotency_key: keys.current.for(statement),
        },
      });
      setEvent(event_id);
      setState("saved");
    } catch (error) {
      setProblem({ why: messageOf(error), account: needsAccount(error) });
      setState("writing");
    }
  }

  if (state === "saved") {
    return (
      <div className="rise">
        <p role="status" lang={lang} className="text-lead mb-4">
          {t.reflectionSaved}
        </p>
        {props.keepFor && (
          <KeepWords source={{ event_id: event }} words={text} {...props.keepFor} />
        )}
      </div>
    );
  }
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <label htmlFor="reflection" lang={lang} className="display text-title block">
        {t.reflect}
      </label>
      <Textarea
        id="reflection"
        value={text}
        rows={3}
        maxLength={4000}
        placeholder={t.reflectHolder}
        onChange={(event) => setText(event.target.value)}
        className="mt-5"
      />
      {problem && (
        <div role="alert" className="text-brick mt-2">
          <p>{problem.why}</p>
          {problem.account && <AccountLink className="mt-3" />}
        </div>
      )}
      <Button
        type="submit"
        variant="outline"
        lang={lang}
        className="mt-3"
        disabled={!text.trim() || state === "saving"}
      >
        {t.saveReflection}
      </Button>
    </form>
  );
}
