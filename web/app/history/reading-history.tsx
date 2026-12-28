"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import useSWRInfinite from "swr/infinite";

import { ConfirmDelete } from "@/components/confirm-delete";
import { TrashIcon } from "@/components/icons";
import { Loading, Problem } from "@/components/loading";
import { Older } from "@/components/older";
import { FromMemory } from "@/components/reader/from-memory";
import { Button } from "@/components/ui/button";
import { messageOf, send } from "@/lib/api";
import { besideOf, focusOn } from "@/lib/focus";
import { byDay, type Entry, historyPath, journal, lasted } from "@/lib/journal";
import { languageOf } from "@/lib/languages";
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
  const [only, setOnly] = useState<Entry["type"] | "all">("all");
  const {
    data: pages,
    error,
    size,
    setSize,
    isValidating,
    mutate,
  } = useSWRInfinite<History>(
    (_, previous: History | null) =>
      previous && !previous.next ? null : historyPath(only, { before: previous?.next ?? "" }),
    // An entry can be deleted on another page of the app. Then no part of the list is old.
    { revalidateAll: true },
  );
  const [deleting, setDeleting] = useState<Entry | null>(null);
  const days = useMemo(() => byDay(journal(pages ?? [])), [pages]);
  const older = Boolean(pages?.at(-1)?.next);
  const waiting = isValidating && size > (pages?.length ?? 0);

  async function remove(entry: Entry) {
    setDeleting(null);
    const beside = besideOf(entry.id);
    try {
      await send(
        "DELETE",
        entry.type === "highlight" ? `/highlights/${entry.id}` : `/events/${entry.id}`,
      );
      await mutate();
      toast(`Deleted the ${NAMES[entry.type]}`);
      focusOn(beside);
    } catch (problem) {
      toast.error(messageOf(problem));
    }
  }

  return (
    <>
      <fieldset className="-mx-5 flex min-w-0 [scrollbar-width:none] gap-1 overflow-x-auto px-5 py-1 sm:-mx-1 sm:flex-wrap sm:px-1">
        <legend className="sr-only">Show</legend>
        {FILTERS.map((filter) => (
          <label
            key={filter.id}
            className="has-checked:bg-aqua has-checked:ring-voice hover:bg-wash has-focus-visible:outline-ring relative flex min-h-11 shrink-0 cursor-pointer items-center rounded-lg px-4 transition-colors duration-300 has-checked:text-[#14302f] has-checked:ring-2 has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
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

      {!pages &&
        (error ? (
          <Problem message={messageOf(error)} onRetry={() => mutate()} />
        ) : (
          <Loading label="Opening your history" />
        ))}
      {pages && days.length === 0 && !older && (
        <p className="mt-12">
          {only === "all" ? "Nothing here yet." : `No ${NAMES[only]}s yet.`}{" "}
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
                id={entry.id}
                className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 py-4 sm:grid-cols-[6rem_minmax(0,1fr)_auto] sm:gap-x-8"
              >
                <time
                  dateTime={entry.at}
                  className="text-sand-text text-small col-span-2 pt-1 tabular-nums sm:col-span-1"
                >
                  {time.format(new Date(entry.at))}
                </time>
                <div className="min-w-0">
                  <EntryBody entry={entry} onChanged={() => void mutate()} />
                </div>
                {entry.type !== "session" && (
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Delete the ${NAMES[entry.type]}: ${wordsOf(entry)}`}
                    className="text-soft"
                    onClick={() => setDeleting(entry)}
                  >
                    <TrashIcon />
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}
      <Older
        older={{ any: older, waiting, error, show: () => void setSize(size + 1) }}
        label="Show older entries"
      />

      <p className="text-soft mt-20">
        You can delete all history, or stop its use for research, in{" "}
        <Link href="/settings#privacy" className="link">
          Settings
        </Link>
        .
      </p>

      <ConfirmDelete
        open={deleting !== null}
        title={`Delete this ${deleting ? NAMES[deleting.type] : ""}?`}
        keep="Keep it"
        action="Delete"
        onClose={() => setDeleting(null)}
        onDelete={() => deleting && void remove(deleting)}
      >
        {deleting && <span lang={languageOf(wordsOf(deleting))}>“{wordsOf(deleting)}”</span>} You
        cannot undo it.
      </ConfirmDelete>
    </>
  );
}

/** The first words of an entry, so that the reader knows which one they delete. */
function wordsOf(entry: Entry): string {
  const words =
    entry.type === "question"
      ? entry.item.question.question
      : entry.type === "highlight"
        ? entry.item.quote
        : entry.type === "reflection"
          ? entry.item.payload.text
          : entry.type === "wish"
            ? entry.item.payload.value
            : entry.item.book_title;
  if (!words) return "";
  return words.length > 80 ? `${words.slice(0, 79).trimEnd()}…` : words;
}

const TOLD = {
  session: "You wanted this for one reading session",
  book: "You told Mitro to remember this for one book",
  all: "You told Mitro to remember this",
};

function EntryBody({ entry, onChanged }: { entry: Entry; onChanged: () => void }) {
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
        {entry.item.without_memory && (
          <p className="text-soft">Without memory. Mitro learns nothing from this session.</p>
        )}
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
        {note && (
          <p lang={languageOf(note)} className="mt-2">
            {note}
          </p>
        )}
        <Place href={`/read/${book_id}${seq ? `?at=${seq}` : ""}`}>
          {[book_title, chapter_title].filter(Boolean).join(", ")}
        </Place>
      </>
    );
  }
  if (entry.type === "reflection") {
    return (
      <>
        <p lang={languageOf(entry.item.payload.text ?? "")}>{entry.item.payload.text}</p>
        <p className="text-soft">Your reflection on {entry.item.book_title}</p>
      </>
    );
  }
  if (entry.type === "wish") {
    return (
      <>
        <p lang={languageOf(entry.item.payload.value ?? "")}>{entry.item.payload.value}</p>
        <p className="text-soft">{TOLD[entry.item.payload.scope ?? "all"]}</p>
      </>
    );
  }
  const { question, explanation, memories, book_id, book_title } = entry.item;
  const cited = explanation?.citations[0];
  return (
    <>
      <p>
        <span lang={languageOf(question.question)}>{question.question}</span>
        {question.input_mode === "voice" && <span className="text-soft"> (asked by voice)</span>}
      </p>
      {explanation ? (
        <>
          <p
            lang={explanation.answer_language}
            className="font-book text-voice mt-3 max-w-[40rem] text-lg leading-relaxed whitespace-pre-line"
          >
            {explanation.answer}
          </p>
          <FromMemory
            memories={memories}
            language={explanation.answer_language}
            onChanged={onChanged}
          />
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
