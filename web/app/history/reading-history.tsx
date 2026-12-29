"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import useSWRInfinite from "swr/infinite";

import { ConfirmDelete } from "@/components/confirm-delete";
import { AskIcon, ExplainIcon, HighlightIcon, JournalIcon, NoteIcon } from "@/components/icons";
import { Loading, Problem } from "@/components/loading";
import { Older } from "@/components/older";
import { PageHead } from "@/components/page-head";
import { FromMemory } from "@/components/reader/from-memory";
import { SearchField } from "@/components/search-field";
import { searchable } from "@/lib/search";
import { Button } from "@/components/ui/button";
import { ActionItem, ActionMenu } from "@/components/ui/menu";
import { FilterRow } from "@/components/ui/tab-row";
import { messageOf, send } from "@/lib/api";
import { SPREAD } from "@/lib/column";
import { besideOf, focusOn } from "@/lib/focus";
import { byDay, type Entry, historyPath, journal, lasted, matchesEntry } from "@/lib/journal";
import { languageOf } from "@/lib/languages";
import { placeIn } from "@/lib/today";
import type { History } from "@/lib/types";
import { fill, useWords } from "@/lib/words";
import { NAV } from "@/lib/words/nav";
import { HISTORY, SHARED } from "@/lib/words/pages";

const FILTERS = ["all", "session", "question", "reflection", "highlight", "wish"] as const;

const NAMES: Record<Entry["type"], string> = {
  session: "session",
  question: "question",
  reflection: "reflection",
  highlight: "highlight",
  wish: "answer wish",
};

const ICONS = {
  session: ExplainIcon,
  question: AskIcon,
  reflection: JournalIcon,
  highlight: HighlightIcon,
  wish: NoteIcon,
};

const time = new Intl.DateTimeFormat("en-IN", { hour: "numeric", minute: "2-digit" });

export function HistoryHead() {
  const { t, lang } = useWords(HISTORY);
  const { t: nav } = useWords(NAV);
  return (
    <div lang={lang}>
      <PageHead title={nav.history}>{t.about}</PageHead>
    </div>
  );
}

export function ReadingHistory() {
  const { t, lang } = useWords(HISTORY);
  const { t: shared } = useWords(SHARED);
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
  const [query, setQuery] = useState("");
  const needle = searchable(query.trim());
  const days = useMemo(
    () => byDay(journal(pages ?? []).filter((entry) => matchesEntry(entry, needle))),
    [pages, needle],
  );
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
      <div
        lang={lang}
        className="flex flex-col gap-3 lg:flex-row-reverse lg:items-center lg:justify-between lg:gap-8"
      >
        <SearchField label={t.search} value={query} onChange={setQuery} />
        <FilterRow
          label={t.show}
          value={only}
          options={FILTERS.map((id) => [id, t[id]] as const)}
          onChange={setOnly}
          className="min-w-0"
        />
      </div>

      {!pages &&
        (error ? (
          <Problem message={messageOf(error)} onRetry={() => mutate()} />
        ) : (
          <Loading label="Opening your history" form="list" />
        ))}
      {pages &&
        days.length === 0 &&
        !older &&
        (only !== "all" || needle ? (
          <div lang={lang} className="py-10 text-center">
            <p role="status" className="display text-title">
              {t.noMatch}
            </p>
            <Button
              variant="outline"
              className="mt-4"
              onClick={() => {
                setOnly("all");
                setQuery("");
              }}
            >
              {t.showAll}
            </Button>
          </div>
        ) : (
          <p className="mt-12">
            No reading history yet.{" "}
            <Link href="/library" className="link">
              Open a book
            </Link>
          </p>
        ))}
      {days.map(({ day, entries }) => (
        <section key={day} className="mt-9">
          <h2 className="display text-title">{day}</h2>
          <ul className="divide-rule border-rule mt-4 divide-y border-y">
            {entries.map((entry) => {
              const Icon = ICONS[entry.type];
              return (
                <li key={entry.id} id={entry.id} className="relative py-5 pr-12 break-words">
                  <div className={`${SPREAD} gap-y-2`}>
                    <div className="flex min-w-0 items-start gap-3 sm:gap-4">
                      <span
                        title={NAMES[entry.type]}
                        className="bg-wash text-voice grid size-9 shrink-0 place-items-center rounded-full"
                      >
                        <Icon />
                      </span>
                      <div className="min-w-0">
                        <EntryBody entry={entry} onChanged={() => void mutate()} />
                      </div>
                    </div>
                    <div className="text-small min-w-0 pl-12 sm:pl-13 lg:pl-0">
                      <time dateTime={entry.at} className="text-sand-text tabular-nums">
                        {time.format(new Date(entry.at))}
                      </time>
                      <From entry={entry} />
                    </div>
                  </div>
                  {entry.type !== "session" && (
                    <ActionMenu
                      label={fill(shared.actions, { name: wordsOf(entry) })}
                      className="absolute top-3.5 -right-2.5"
                    >
                      <ActionItem danger lang={lang} onClick={() => setDeleting(entry)}>
                        {shared.delete}
                      </ActionItem>
                    </ActionMenu>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      ))}
      <Older
        older={{ any: older, waiting, error, show: () => void setSize(size + 1) }}
        label={t.older}
      />

      <p lang={lang} className="text-soft mt-12">
        <Link href="/settings#privacy" className="link tap">
          {t.privacy}
        </Link>
      </p>

      <ConfirmDelete
        open={deleting !== null}
        lang={lang}
        title={t.deleteAsk}
        keep={shared.keep}
        action={shared.delete}
        onClose={() => setDeleting(null)}
        onDelete={() => deleting && void remove(deleting)}
      >
        {deleting && <span lang={languageOf(wordsOf(deleting))}>“{wordsOf(deleting)}”</span>}{" "}
        {t.deleteHelp}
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

/** What was said, asked or marked. */
function EntryBody({ entry, onChanged }: { entry: Entry; onChanged: () => void }) {
  switch (entry.type) {
    case "session": {
      const { book_title, questions, highlights } = entry.item;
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
        </>
      );
    }
    case "highlight": {
      const { quote, note } = entry.item;
      return (
        <>
          <p lang="en" className="font-book text-lead">
            <mark className="mark">{quote}</mark>
          </p>
          {note && (
            <p lang={languageOf(note)} className="mt-2">
              {note}
            </p>
          )}
        </>
      );
    }
    case "reflection":
      return (
        <p lang={languageOf(entry.item.payload.text ?? "")} className="font-book text-lead">
          {entry.item.payload.text}
        </p>
      );
    case "wish":
      return (
        <p lang={languageOf(entry.item.payload.value ?? "")} className="font-book text-lead">
          {entry.item.payload.value}
        </p>
      );
    case "question": {
      const { question, explanation, memories } = entry.item;
      return (
        <>
          <p>
            <span lang={languageOf(question.question)}>{question.question}</span>
            {question.input_mode === "voice" && (
              <span className="text-soft"> (asked by voice)</span>
            )}
          </p>
          {explanation ? (
            <>
              <p
                lang={explanation.answer_language}
                className="font-book text-voice text-lead mt-2 whitespace-pre-line"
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
        </>
      );
    }
  }
}

/** The place in the book that the entry belongs to. */
function From({ entry }: { entry: Entry }) {
  switch (entry.type) {
    case "session": {
      const { start_chapter, end_chapter } = entry.item;
      return (
        <p className="text-soft">
          {start_chapter === end_chapter ? start_chapter : `${start_chapter} to ${end_chapter}`}
        </p>
      );
    }
    case "reflection":
      return <p className="text-soft">Your reflection on {entry.item.book_title}</p>;
    case "wish":
      return (
        <p className="text-soft">
          {entry.item.payload.scope === "session"
            ? "You wanted this for one reading session"
            : entry.item.payload.scope === "book"
              ? "You told Mitro to remember this for one book"
              : "You told Mitro to remember this"}
        </p>
      );
    case "highlight": {
      const { book_id, seq, book_title, chapter_title } = entry.item;
      return <Place book={book_id} seq={seq} names={[book_title, chapter_title]} />;
    }
    case "question": {
      const cited = entry.item.explanation?.citations[0];
      const { book_id, book_title } = entry.item;
      return <Place book={book_id} seq={cited?.seq} names={[book_title, cited?.chapter_title]} />;
    }
  }
}

function Place({
  book,
  seq,
  names,
}: {
  book: string;
  seq: number | null | undefined;
  names: (string | null | undefined)[];
}) {
  return (
    <p>
      <Link href={placeIn(book, seq ?? undefined)} className="link tap">
        {names.filter(Boolean).join(", ")}
      </Link>
    </p>
  );
}
