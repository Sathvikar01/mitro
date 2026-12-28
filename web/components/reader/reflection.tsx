"use client";

import { useRef, useState } from "react";
import { mutate } from "swr";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { messageOf, send } from "@/lib/api";
import { RetryKey } from "@/lib/retry-key";

/** The reader's own words. They are stored as the reader's statement, never as Mitro's. */
export function Reflection(props: { bookId: string; passageId: string; sessionId: string | null }) {
  const [text, setText] = useState("");
  const [state, setState] = useState<"writing" | "saving" | "saved">("writing");
  const [problem, setProblem] = useState<string | null>(null);
  const keys = useRef(new RetryKey());

  async function save() {
    setState("saving");
    setProblem(null);
    const statement = { event_type: "REFLECTION_RECORDED", text: text.trim() };
    try {
      await send("POST", "/statements", {
        body: {
          statement,
          book_id: props.bookId,
          passage_id: props.passageId,
          session_id: props.sessionId,
          idempotency_key: keys.current.for(statement),
        },
      });
      setState("saved");
      void mutate("/history");
    } catch (error) {
      setProblem(messageOf(error));
      setState("writing");
    }
  }

  if (state === "saved") {
    return (
      <p role="status" className="rise text-lead">
        Your reflection is saved. You can find it in History.
      </p>
    );
  }
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <label htmlFor="reflection" className="display text-title block">
        What stays with you from this chapter?
      </label>
      <Textarea
        id="reflection"
        value={text}
        rows={3}
        maxLength={4000}
        placeholder="In any language, in your own words"
        onChange={(event) => setText(event.target.value)}
        className="mt-5"
      />
      {problem && (
        <p role="alert" className="text-brick mt-2">
          {problem}
        </p>
      )}
      <Button
        type="submit"
        variant="outline"
        className="mt-3"
        disabled={!text.trim() || state === "saving"}
      >
        Save reflection
      </Button>
    </form>
  );
}
