"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";

import { TrashIcon } from "@/components/icons";
import { Loading, Problem } from "@/components/loading";
import { FromMemory } from "@/components/reader/answer-view";
import { Button } from "@/components/ui/button";
import { messageOf, send } from "@/lib/api";
import { byDay, type Entry, journal, lasted } from "@/lib/journal";
import type { History } from "@/lib/types";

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
  wish: "request to Mitro",
};

const time = new Intl.DateTimeFormat("en-IN", { hour: "numeric", minute: "2-digit" });

export function ReadingHistory() {
  const { data: history, error, mutate } = useSWR<History>("/history");
  const [only, setOnly] = useState<Entry["type"] | "all">("all");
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
      <fieldset className="-ml-4 flex flex-wrap gap-1">
        <legend className="sr-only">Show</legend>
        {FILTERS.map((filter) => (
          <label
            key={filter.id}
            className="has-checked:bg-aqua hover:bg-wash has-focus-visible:outline-ring flex min-h-11 cursor-pointer items-center rounded-lg px-4 transition-colors duration-300 has-checked:text-[#14302f] has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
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
          <Link href="/library" className="link">
            Open a book
          </Link>{" "}
          and this page fills up as you read.
        </p>
      )}
      {days.map(({ day, entries }) => (
        <section key={day} className="mt-14">
          <h2 className="display text-title">{day}</h2>
          <ul className="mt-4 space-y-4">
            {entries.map((entry) => (
              <li
                key={entry.id}
                className="reveal grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 py-4 sm:grid-cols-[6rem_minmax(0,1fr)_auto] sm:gap-x-8"
              >
                <time
                  dateTime={entry.at}
                  className="text-sand-text text-small col-span-2 pt-1 tabular-nums sm:col-span-1"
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
                    className="text-soft"
                    onClick={() =>
                      remove(
                        entry.type === "highlight"
                          ? `/highlights/${entry.id}`
                          : `/events/${entry.id}`,
                        `Deleted the ${NAMES[entry.type]}`,
                      )
                    }
                  >
                    <TrashIcon />
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}

      <p className="text-soft mt-20">
        You can delete all history, or stop its use for research, in{" "}
        <Link href="/settings#privacy" className="link">
          Settings
        </Link>
        .
      </p>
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
        <p className="text-soft">
          {start_chapter === end_chapter ? start_chapter : `${start_chapter} to ${end_chapter}`}
        </p>
      </>
    );
  }
  if (entry.type === "highlight") {
    const { quote, note, book_title, chapter_title, book_id, seq } = entry.item;
    return (
      <>
        <p lang="en" className="font-book max-w-[40rem] text-[1.375rem] leading-relaxed">
          <mark className="mark">{quote}</mark>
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
        <p className="text-soft">Your reflection on {entry.item.book_title}</p>
      </>
    );
  }
  if (entry.type === "wish") {
    return (
      <>
        <p>{entry.item.payload.value}</p>
        <p className="text-soft">You told Mitro to remember this</p>
      </>
    );
  }
  const { question, explanation, memories, book_id, book_title } = entry.item;
  const cited = explanation?.citations[0];
  return (
    <>
      <p>
        {question.question}
        {question.input_mode === "voice" && <span className="text-soft"> (asked by voice)</span>}
      </p>
      {explanation ? (
        <>
          <p className="font-book text-voice mt-3 max-w-[40rem] text-lg leading-relaxed whitespace-pre-line">
            {explanation.answer}
          </p>
          <FromMemory memories={memories} language={explanation.answer_language} />
        </>
      ) : (
        <p className="text-soft mt-2">Mitro did not give an answer.</p>
      )}
      <Place href={`/read/${book_id}${cited ? `?at=${cited.seq}` : ""}`}>
        {[book_title, cited?.chapter_title].filter(Boolean).join(", ")}
      </Place>
    </>
  );
}

function Place({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <p className="text-small mt-3">
      <Link href={href} className="link">
        {children}
      </Link>
    </p>
  );
}
