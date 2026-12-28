"use client";

import { toast } from "sonner";
import useSWR from "swr";

import { Tell } from "@/components/tell";
import { messageOf, send } from "@/lib/api";
import { languageOf } from "@/lib/languages";
import { ownWords, whereOf } from "@/lib/memory";
import { restoreMemory, stopMemory, tellMitro } from "@/lib/memory-actions";
import type { Book, Memory, Scope, SessionWish } from "@/lib/types";
import { useMemories } from "@/lib/use-memories";

/** The wishes that shape the answers in the open book. The narrowest ones come first. */
export function WishesHere({ book, sessionId }: { book: Book; sessionId: string | null }) {
  const now = useSWR<SessionWish[]>(sessionId && `/sessions/${sessionId}/wishes`);
  const saved = useMemories({ part: "wishes" });
  const here = (saved.memories ?? [])
    .filter(({ book_id }) => !book_id || book_id === book.id)
    .sort(
      (a, b) =>
        Number(!a.book_id) - Number(!b.book_id) || (a.pin ?? Infinity) - (b.pin ?? Infinity),
    );

  async function change(run: () => Promise<unknown>, done: string, undo?: () => void) {
    try {
      await run();
      await Promise.all([now.mutate(), saved.refresh()]);
      toast(done, undo && { action: { label: "Undo", onClick: undo }, duration: 10_000 });
      return true;
    } catch (problem) {
      toast.error(messageOf(problem));
      return false;
    }
  }
  const tell = (words: string, scope: Scope) =>
    change(async () => {
      await tellMitro(words, scope, { bookId: book.id, sessionId });
      if (scope !== "session") await send("POST", "/memories/consolidation");
    }, "Mitro has your words");
  const stop = ({ id }: Memory) =>
    void change(
      () => stopMemory(id),
      "Mitro does not use this now",
      () => void change(() => restoreMemory(id), "Mitro uses this again"),
    );
  const end = ({ event_id }: SessionWish) =>
    void change(() => send("DELETE", `/events/${event_id}`), "This has ended");

  return (
    <details className="px-6 pb-6">
      <summary className="link tap w-fit cursor-pointer">How you like your answers</summary>
      {(now.data?.length || here.length > 0) && (
        <ul className="mt-4 space-y-4">
          {now.data?.map((wish) => (
            <Wish
              key={wish.event_id}
              words={wish.text}
              where="Only now, until you close this book"
              act="End this"
              onAct={() => end(wish)}
            />
          ))}
          {here.map((memory) => (
            <Wish
              key={memory.id}
              words={ownWords(memory)}
              where={`${memory.book_id ? "Only in this book" : whereOf(memory)}${memory.pin ? ", pinned" : ""}`}
              act="Stop using"
              onAct={() => stop(memory)}
            />
          ))}
        </ul>
      )}
      <Tell scopes={["session", "book", "all"]} thisBook onTell={tell} />
    </details>
  );
}

function Wish({
  words,
  where,
  act,
  onAct,
}: {
  words: string;
  where: string;
  act: string;
  onAct: () => void;
}) {
  return (
    <li>
      <p lang={languageOf(words)} className="font-book text-lg break-words">
        {words}
      </p>
      <p className="text-soft text-small mt-1">{where}</p>
      <button
        type="button"
        aria-label={`${act}: ${words}`}
        onClick={onAct}
        className="text-small link tap mt-1"
      >
        {act}
      </button>
    </li>
  );
}
