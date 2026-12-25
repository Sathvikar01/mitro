"use client";

import { Trash2 } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";

import { Loading, Problem } from "@/components/loading";
import { FromMemory } from "@/components/reader/answer-view";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { messageOf, send } from "@/lib/api";
import { byDay, type Entry, journal, lasted } from "@/lib/journal";
import type { History, Profile } from "@/lib/types";

const FILTERS: { id: Entry["type"] | "all"; name: string }[] = [
  { id: "all", name: "Everything" },
  { id: "session", name: "Sessions" },
  { id: "question", name: "Questions" },
  { id: "reflection", name: "Reflections" },
  { id: "highlight", name: "Highlights" },
];

const NAMES: Record<Entry["type"], string> = {
  session: "session",
  question: "question",
  reflection: "reflection",
  highlight: "highlight",
  wish: "request to Serene",
};

const time = new Intl.DateTimeFormat("en-IN", { hour: "numeric", minute: "2-digit" });

export function ReadingHistory() {
  const { data: history, error, mutate } = useSWR<History>("/history");
  const [only, setOnly] = useState<Entry["type"] | "all">("all");
  const [clearing, setClearing] = useState(false);
  const days = useMemo(() => byDay(history ? journal(history, only) : []), [history, only]);
  if (error && !history) return <Problem message={messageOf(error)} onRetry={() => mutate()} />;
  if (!history) return <Loading label="Opening your history" />;

  async function remove(path: string, done: string) {
    try {
      await send("DELETE", path);
      await mutate();
      toast(done);
    } catch (problem) {
      toast.error(messageOf(problem));
    }
  }

  return (
    <>
      <h1 className="font-book text-4xl">History</h1>
      <p className="text-ink-soft mt-2 max-w-[56ch] text-pretty">
        Only things that happened while you read. You can delete each one. What Serene remembers
        from it goes too.
      </p>
      <fieldset className="mt-6 flex flex-wrap gap-2">
        <legend className="sr-only">Show</legend>
        {FILTERS.map((filter) => (
          <label
            key={filter.id}
            className="border-input has-checked:border-peacock has-checked:bg-peacock-wash has-focus-visible:ring-ring/50 cursor-pointer rounded-full border px-4 py-1.5 has-focus-visible:ring-3"
          >
            <input
              type="radio"
              name="filter"
              className="sr-only"
              checked={only === filter.id}
              onChange={() => setOnly(filter.id)}
            />
            {filter.name}
          </label>
        ))}
      </fieldset>

      {days.length === 0 && (
        <p className="mt-12">
          Nothing here yet.{" "}
          <Link href="/library" className="text-peacock underline underline-offset-4">
            Open a book
          </Link>{" "}
          and this page fills up as you read.
        </p>
      )}
      {days.map(({ day, entries }) => (
        <section key={day} className="mt-10">
          <h2 className="font-book text-2xl">{day}</h2>
          <ul>
            {entries.map((entry) => (
              <li
                key={entry.id}
                className="grid grid-cols-[1fr_auto] gap-x-4 py-4 sm:grid-cols-[5.5rem_1fr_auto]"
              >
                <time
                  dateTime={entry.at}
                  className="text-ink-soft col-span-2 tabular-nums sm:col-span-1"
                >
                  {time.format(new Date(entry.at))}
                </time>
                <div className="min-w-0">
                  <EntryBody entry={entry} />
                </div>
                {entry.type !== "session" && (
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Delete this ${NAMES[entry.type]}`}
                    className="text-ink-soft"
                    onClick={() =>
                      remove(
                        entry.type === "highlight"
                          ? `/highlights/${entry.id}`
                          : `/events/${entry.id}`,
                        `Deleted the ${NAMES[entry.type]}`,
                      )
                    }
                  >
                    <Trash2 />
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}

      <YourData onClear={() => setClearing(true)} />
      <Dialog open={clearing} onOpenChange={setClearing}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete all history?</DialogTitle>
            <DialogDescription>
              This deletes every session, question, answer, reflection, highlight, everything that
              Serene remembers, and your place in every book. The books stay. You cannot undo it.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose render={<Button variant="outline" />}>Keep history</DialogClose>
            <Button
              variant="destructive"
              onClick={() => {
                setClearing(false);
                void remove("/history", "Deleted all history");
              }}
            >
              Delete all history
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

function EntryBody({ entry }: { entry: Entry }) {
  if (entry.type === "session") {
    const { book_title, start_chapter, end_chapter, questions, highlights } = entry.item;
    const counts = [
      questions && `${questions} ${questions === 1 ? "question" : "questions"}`,
      highlights && `${highlights} ${highlights === 1 ? "highlight" : "highlights"}`,
    ].filter(Boolean);
    return (
      <>
        <p>
          Read <cite className="font-book not-italic">{book_title}</cite> for {lasted(entry.item)}
          {counts.length > 0 && `, with ${counts.join(" and ")}`}
        </p>
        <p className="text-ink-soft">
          {start_chapter === end_chapter ? start_chapter : `${start_chapter} to ${end_chapter}`}
        </p>
      </>
    );
  }
  if (entry.type === "highlight") {
    const { quote, note, book_title, chapter_title, book_id, seq } = entry.item;
    return (
      <>
        <p className="font-book">
          <mark className="mark cursor-auto">{quote}</mark>
        </p>
        {note && <p className="mt-2">{note}</p>}
        <Place href={`/read/${book_id}${seq ? `?at=${seq}` : ""}`}>
          {[book_title, chapter_title].filter(Boolean).join(", ")}
        </Place>
      </>
    );
  }
  if (entry.type === "reflection") {
    return (
      <>
        <p>{entry.item.payload.text}</p>
        <p className="text-ink-soft">Your reflection on {entry.item.book_title}</p>
      </>
    );
  }
  if (entry.type === "wish") {
    return (
      <>
        <p>{entry.item.payload.value}</p>
        <p className="text-ink-soft">You told Serene to remember this</p>
      </>
    );
  }
  const { question, explanation, memories, book_id, book_title } = entry.item;
  const cited = explanation?.citations[0];
  return (
    <>
      <p>
        {question.question}
        {question.input_mode === "voice" && (
          <span className="text-ink-soft"> (asked by voice)</span>
        )}
      </p>
      {explanation ? (
        <>
          <p className="font-book text-peacock mt-2 whitespace-pre-line">{explanation.answer}</p>
          <FromMemory memories={memories} language={explanation.answer_language} />
        </>
      ) : (
        <p className="text-ink-soft mt-2">Serene did not give an answer.</p>
      )}
      <Place href={`/read/${book_id}${cited ? `?at=${cited.seq}` : ""}`}>
        {[book_title, cited?.chapter_title].filter(Boolean).join(", ")}
      </Place>
    </>
  );
}

function Place({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link
      href={href}
      className="text-ink-soft hover:text-peacock mt-1 inline-block underline decoration-transparent underline-offset-4 hover:decoration-current"
    >
      {children}
    </Link>
  );
}

function YourData({ onClear }: { onClear: () => void }) {
  const { data: me, mutate } = useSWR<Profile>("/me");
  async function setConsent(history_consent: boolean) {
    try {
      await mutate(send<Profile>("PATCH", "/me", { body: { history_consent } }), {
        revalidate: false,
      });
      toast(history_consent ? "Your history can be used for research" : "Research use stopped");
    } catch (problem) {
      toast.error(messageOf(problem));
    }
  }
  return (
    <section className="bg-page mt-16 rounded-lg px-6 py-6">
      <h2 className="font-book text-2xl">Your data</h2>
      <label className="mt-3 flex cursor-pointer items-start gap-3">
        <input
          type="checkbox"
          className="accent-peacock mt-1.5 size-4 shrink-0"
          disabled={!me}
          checked={Boolean(me?.history_consent_at)}
          onChange={(event) => setConsent(event.target.checked)}
        />
        <span className="max-w-[56ch] text-pretty">
          The Serene Reads team can use my reading history to design and test the next version. I
          can stop this at any time.
        </span>
      </label>
      <Button variant="destructive" size="lg" className="mt-5" onClick={onClear}>
        <Trash2 />
        Delete all history
      </Button>
    </section>
  );
}
