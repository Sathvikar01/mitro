"use client";

import Link from "next/link";
import {
  type CSSProperties,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";
import { toast } from "sonner";
import useSWR, { useSWRConfig } from "swr";

import {
  AskIcon,
  BackIcon,
  CloseIcon,
  DownIcon,
  FocusIcon,
  HighlightIcon,
  JournalIcon,
  NoteIcon,
} from "@/components/icons";
import { Loading, Problem } from "@/components/loading";
import { Button, buttonVariants } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { messageOf, send } from "@/lib/api";
import { focusOn } from "@/lib/focus";
import { languageOf } from "@/lib/languages";
import { FRAMES } from "@/lib/moments";
import { useMedia, useStored, useTab } from "@/lib/stored";
import { readerId } from "@/lib/supabase";
import { type Mark, percentRead, sharing, toMark } from "@/lib/text";
import type {
  BookWithChapters,
  Chapter,
  ChapterRef,
  Citation,
  Highlight,
  Moment,
  PastQuestion,
  PickedText,
  Today,
} from "@/lib/types";
import { todayPath, visitEnds } from "@/lib/today";
import { useMoment } from "@/lib/use-moment";
import { useReading } from "@/lib/use-reading";

import { AnswerView } from "./answer-view";
import { ChapterText } from "./chapter-text";
import { Companion, type Preset } from "./companion";
import { BookJournal } from "./book-journal";
import { Contents, SearchIcon } from "./contents";
import { Margin, type Note } from "./margin";
import { MomentNote } from "./moment-note";
import { NoteEditor } from "./note-editor";
import { Reflection } from "./reflection";
import { type SelectionAction, SelectionBar } from "./selection-bar";
import { TextSettings, useReadingPage } from "./text-settings";

type Panel =
  | {
      type: "ask";
      key: string;
      anchor: string;
      /** The last marked passage, or the one that the reader was at. */
      seq: number;
      picked: PickedText | null;
      preset: Preset | null;
    }
  | { type: "note"; key: string; anchor: string; highlightId: string }
  | { type: "past"; key: string; anchor: string }
  | { type: "moment"; key: string; anchor: string; moment: Moment };

type Target = { seq: number; flash: boolean };

const RESUME_AT = 0.22; // A reopened passage stands here, as a share of the window height.
const READ_LINE = 0.5; // The last passage that starts above this line is the current one.

export function Reader({
  book,
  at,
  again,
  onReady,
}: {
  book: BookWithChapters;
  at: number | null;
  /** The reader starts a finished book from its first page. */
  again: boolean;
  /** The first chapter, or the reason why it is not here, is on the page. */
  onReady: () => void;
}) {
  const [quiet, setQuiet] = useTab(`mitro:without-memory:${readerId()}:${book.id}`);
  const { sessionId, saving, place, moveTo } = useReading(book, quiet);
  const [openedAt] = useState(book.current_seq);
  const [target, setTarget] = useState<Target>({
    seq: at ?? (again ? 1 : book.current_seq) ?? 1,
    flash: at !== null,
  });
  // The place to keep while the reader only looks at a quotation from a link.
  const [kept, setKept] = useState<number | null>(
    at !== null && book.current_seq !== null && at !== book.current_seq ? book.current_seq : null,
  );
  const [ordinal, setOrdinal] = useState(() => chapterOf(book, target.seq).ordinal);
  const [panel, setPanel] = useState<Panel | null>(null);
  // The question panel lives in its own element, which moves between the margin and the sheet. So
  // the answer, the typed words and a request on its way stay when the window or the chapter changes.
  const [desk] = useState(() => document.createElement("div"));
  // The answer that is open in the panel with this key.
  const [open, setOpen] = useState<{ panel: string; answer: string | null } | null>(null);
  // "Only up to here", for a reader who went back in this book. The device keeps the choice.
  const [onlyHere, setOnlyHere] = useStored(`mitro:only-here:${readerId()}:${book.id}`, 0);
  const { cache, mutate: keep } = useSWRConfig();
  const [contents, setContents] = useState<"chapters" | "search" | null>(null);
  const [journalOpen, setJournalOpen] = useState(false);
  const text = useRef<HTMLDivElement>(null);
  const here = useRef<{ id: string; seq: number } | null>(null);
  const page = useReadingPage();
  const [focus, setFocus] = useState(false);
  const {
    moment: noticed,
    reach,
    dismiss,
  } = useMoment({
    bookId: book.id,
    start: { seq: target.seq, chapter: ordinal },
    sessionId,
    furthest: place.furthest_seq,
    on: !quiet && !focus,
  });
  const focusButton = useRef<HTMLButtonElement>(null);
  const wide = useMedia("(min-width: 70rem)");
  const tablet = useMedia("(min-width: 48rem)");
  const hasMargin = wide && !focus;
  // The line of the book that the eye is on, and the scroll that the app itself made to keep it.
  const eye = useRef<{ seq: string; share: number; top: number } | null>(null);
  const own = useRef<number | null>(null);
  const width = useRef(0);

  const {
    data: chapter,
    error,
    mutate: retry,
  } = useSWR<Chapter>(`/books/${book.id}/chapters/${ordinal}`, {
    revalidateIfStale: false,
  });
  const { data: highlights, mutate: setHighlights } = useSWR<Highlight[]>(
    `/books/${book.id}/highlights?chapter=${ordinal}`,
  );
  const { data: questions, mutate: refreshQuestions } = useSWR<PastQuestion[]>(
    `/books/${book.id}/questions?chapter=${ordinal}`,
  );
  // The plan is an extra. Without it, the page is complete.
  const { data: today } = useSWR<Today>(todayPath(book.id), { shouldRetryOnError: false });
  const stopAfter = today?.plan?.book_id === book.id ? today.plan.to_seq : null;
  const passages = useMemo(() => chapter?.passages ?? [], [chapter]);

  const ready = useRef(onReady);
  useEffect(() => {
    if (chapter || error) ready.current();
  }, [chapter, error]);

  // Go to the target passage when its chapter is on the page. After the first one, the keyboard and
  // the screen reader go there too.
  const landed = useRef(false);
  useEffect(() => {
    const element =
      chapter && text.current?.querySelector<HTMLElement>(`[data-seq="${target.seq}"]`);
    if (!element) return;
    const passage = chapter.passages.find((p) => p.seq === target.seq)!;
    here.current = { id: passage.id, seq: passage.seq };
    const first = target.seq === chapter.first_seq;
    const top =
      window.scrollY + element.getBoundingClientRect().top - window.innerHeight * RESUME_AT;
    window.scrollTo({ top: first ? 0 : top, behavior: "instant" });
    if (landed.current) focusOn(element);
    landed.current = true;
    if (target.flash) {
      element.classList.add("found");
      element.addEventListener("animationend", () => element.classList.remove("found"), {
        once: true,
      });
    }
  }, [chapter, target]);

  // A new start moves the place, and nothing else: the notes, the history and the end stay. Then the
  // address is the one of the book, so that a reload does not start again.
  const restart = useRef(again);
  useEffect(() => {
    if (!restart.current || !sessionId || !passages.length) return;
    restart.current = false;
    moveTo((here.current ?? passages[0]).id, "jump");
    window.history.replaceState(null, "", window.location.pathname);
  }, [sessionId, passages, moveTo]);

  // Save the place while the reader scrolls. Opening a page is not reading, so the scroll that
  // the app itself made does not count.
  useEffect(() => {
    if (!chapter) return;
    let frame = 0;
    let last = target.seq;
    const start = window.scrollY;
    let moved = false;
    const measure = () => {
      frame = 0;
      // The text has a new width, and the line is not put back yet. Do not look before that.
      if (text.current?.clientWidth === width.current) eye.current = lineAtEye(text.current);
      if (own.current !== null) {
        const byApp = Math.abs(window.scrollY - own.current) < 3;
        own.current = null;
        if (byApp) return;
      }
      if (!moved && Math.abs(window.scrollY - start) < 24) return;
      moved = true;
      const line = window.innerHeight * READ_LINE;
      let current: HTMLElement | null = null;
      for (const element of text.current?.querySelectorAll<HTMLElement>("[data-passage]") ?? []) {
        if (element.getBoundingClientRect().top > line) break;
        current = element;
      }
      const seq = Number(current?.dataset.seq);
      if (!current || seq === last) return;
      last = seq;
      here.current = { id: current.dataset.passage!, seq };
      if (kept !== null) {
        if (!visitEnds(target.seq, kept, seq)) return;
        setKept(null);
      }
      moveTo(current.dataset.passage!, "read");
      reach({ seq, chapter: chapter.ordinal }, "read");
    };
    const onScroll = () => {
      frame ||= requestAnimationFrame(measure);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
    };
  }, [chapter, target, moveTo, reach, kept]);

  // Larger text, a turned phone, the focus mode, today's stop and the notice above the text move
  // every line. The line at the eye stays, and this does not count as reading. The browser's own
  // anchor is off: both together move the page two times.
  const keepLine = useCallback(() => {
    const line = eye.current;
    const element = line && text.current?.querySelector<HTMLElement>(`[data-seq="${line.seq}"]`);
    if (!element) return;
    const box = element.getBoundingClientRect();
    // A busy page can have scrolled since the last look. A shorter text also moves the page, to its
    // new end, but that is not the reader.
    const atEnd = window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 1;
    const since = atEnd ? 0 : window.scrollY - line.top;
    const by = box.top + box.height * line.share + since - window.innerHeight * READ_LINE;
    if (Math.abs(by) >= 1) {
      window.scrollBy({ top: by, behavior: "instant" });
      own.current = window.scrollY;
    }
    line.top = window.scrollY - since;
  }, []);
  const visiting = kept !== null;
  useLayoutEffect(keepLine, [keepLine, page.key, focus, visiting, stopAfter]);
  useEffect(() => {
    if (!chapter || !text.current) return;
    const words = text.current;
    width.current = words.clientWidth;
    const size = new ResizeObserver(() => {
      keepLine();
      width.current = words.clientWidth;
    });
    size.observe(words);
    return () => size.disconnect();
  }, [chapter, keepLine]);

  useEffect(() => {
    if (!focus) return;
    const leave = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !event.defaultPrevented) setFocus(false);
    };
    window.addEventListener("keydown", leave);
    const opener = focusButton.current;
    return () => {
      window.removeEventListener("keydown", leave);
      requestAnimationFrame(() => opener?.focus({ preventScroll: true }));
    };
  }, [focus]);

  // A closed note or answer in the margin gives the keyboard back to its passage. A sheet does
  // this by itself.
  useEffect(() => {
    if (!panel || !hasMargin) return;
    const { anchor } = panel;
    return () => {
      requestAnimationFrame(() => {
        if (document.activeElement === document.body) focusOn(passageOf(anchor));
      });
    };
  }, [panel, hasMargin]);

  const goTo = useCallback(
    (seq: number, passageId?: string, flash = true) => {
      setContents(null);
      const { ordinal: chapter } = chapterOf(book, seq);
      setOrdinal(chapter);
      setTarget({ seq, flash });
      reach({ seq, chapter }, "jump");
      if (passageId) {
        setKept(null);
        moveTo(passageId, "jump");
      }
    },
    [book, moveTo, reach],
  );

  async function openChapter(next: ChapterRef, movement: "read" | "jump") {
    setContents(null);
    setPanel(null);
    try {
      const path = `/books/${book.id}/chapters/${next.ordinal}`;
      let loaded = cache.get(path)?.data as Chapter | undefined;
      if (!loaded) {
        loaded = await send<Chapter>("GET", path);
        await keep(path, loaded, { revalidate: false }); // The page shows this copy.
      }
      setOrdinal(next.ordinal);
      setTarget({ seq: next.first_seq, flash: false });
      if (kept !== null && movement === "read" && !visitEnds(target.seq, kept, next.first_seq))
        return;
      setKept(null);
      moveTo(loaded.passages[0].id, movement);
      reach({ seq: next.first_seq, chapter: next.ordinal }, movement);
    } catch (problem) {
      toast.error(messageOf(problem));
    }
  }

  // The reader only looks at the passage, and can go back to the line of this moment.
  const visit = (seq: number) => {
    if (!hasMargin) setPanel(null);
    setKept(kept ?? place.current_seq ?? target.seq);
    goTo(seq);
  };

  const goToCitation = (citation: Pick<Citation, "seq">) => {
    if (!hasMargin) setPanel(null);
    goTo(citation.seq);
  };

  async function addHighlights(picked: PickedText): Promise<Highlight[]> {
    const created = picked.selections.map((s) => ({
      id: crypto.randomUUID(),
      book_id: book.id,
      ...s,
      quote: passages
        .find((p) => p.id === s.passage_id)!
        .content.slice(s.start_offset, s.end_offset),
      note: null,
      created_at: new Date().toISOString(),
    }));
    await setHighlights((old) => [...created, ...(old ?? [])], { revalidate: false });
    try {
      for (const { id, passage_id, start_offset, end_offset } of created) {
        await send("POST", `/books/${book.id}/highlights`, {
          body: { id, passage_id, start_offset, end_offset, session_id: sessionId },
        });
      }
      return created;
    } catch (problem) {
      toast.error(`The highlight is not saved. ${messageOf(problem)}`);
      return [];
    } finally {
      void setHighlights();
    }
  }

  async function onSelection(action: SelectionAction, picked: PickedText) {
    const anchor = picked.selections[0].passage_id;
    if (action === "highlight") {
      focusOn(passageOf(anchor));
      await addHighlights(picked);
    } else if (action === "note") {
      const [first] = await addHighlights(picked);
      if (first) setPanel({ type: "note", key: first.id, anchor, highlightId: first.id });
    } else {
      const preset = action === "ask" ? null : action;
      const last = passages.find((p) => p.id === picked.selections.at(-1)!.passage_id);
      const seq = last?.seq ?? 1;
      setPanel({ type: "ask", key: crypto.randomUUID(), anchor, seq, picked, preset });
    }
  }

  const askHere = () => {
    // A second press should return to a draft or recording, never replace it.
    if (panel?.type === "ask" && desk.isConnected && !(open?.panel === panel.key && open.answer)) {
      desk.scrollIntoView({ block: "nearest" });
      (desk.querySelector("textarea") ?? desk.querySelector("button"))?.focus();
      return;
    }
    const at = here.current ?? passages[0];
    if (!at) return;
    setPanel({
      type: "ask",
      key: crypto.randomUUID(),
      anchor: at.id,
      seq: at.seq,
      picked: null,
      preset: null,
    });
  };

  const readOnHere = () => {
    setKept(null);
    if (here.current) moveTo(here.current.id, "jump");
  };

  const markRead = useCallback(() => {
    setKept(null);
    if (here.current) moveTo(here.current.id, "marked_read");
  }, [moveTo]);

  async function saveNote(highlight: Highlight, note: string) {
    try {
      await send("PATCH", `/highlights/${highlight.id}`, { body: { note, session_id: sessionId } });
      await setHighlights();
      // The reader can open something else while the note is saved. Close only this note.
      setPanel((now) => (now?.type === "note" && now.highlightId === highlight.id ? null : now));
      return true;
    } catch (problem) {
      toast.error(`The note is not saved. ${messageOf(problem)}`);
      return false;
    }
  }

  async function deleteHighlight(highlight: Highlight) {
    setPanel(null);
    try {
      await send("DELETE", `/highlights/${highlight.id}`);
      toast("Deleted the highlight");
    } catch (problem) {
      toast.error(messageOf(problem));
    }
    await setHighlights();
  }

  const marks = useMemo(() => {
    const map = new Map<string, Mark[]>();
    const add = (id: string, mark: Mark) => map.set(id, [...(map.get(id) ?? []), mark]);
    highlights?.forEach((h) => add(h.passage_id, toMark(h)));
    if (panel?.type === "ask") {
      panel.picked?.selections.forEach((s) =>
        add(s.passage_id, {
          id: panel.key,
          start: s.start_offset,
          end: s.end_offset,
          note: false,
          pending: true,
        }),
      );
    }
    return map;
  }, [highlights, panel]);

  const past = useMemo(() => {
    const map = new Map<string, PastQuestion[]>();
    for (const item of questions ?? []) {
      const anchor = item.explanation?.citations[0]?.passage_id;
      if (anchor) map.set(anchor, [...(map.get(anchor) ?? []), item]);
    }
    return map;
  }, [questions]);
  const asked = useMemo(() => new Map([...past].map(([id, items]) => [id, items.length])), [past]);

  const openMark = useCallback(
    (id: string) => {
      const highlight = highlights?.find((h) => h.id === id);
      if (highlight)
        setPanel({ type: "note", key: id, anchor: highlight.passage_id, highlightId: id });
    },
    [highlights],
  );
  const openPast = useCallback(
    (passageId: string) => setPanel({ type: "past", key: `past-${passageId}`, anchor: passageId }),
    [],
  );

  // One at a time, and only on the page that it belongs to.
  const moment = passages.some((p) => p.id === noticed?.passage_id) ? noticed : null;
  const openMoment = useCallback(() => {
    if (moment)
      setPanel({
        type: "moment",
        key: `moment-${moment.id}`,
        anchor: moment.passage_id,
        moment,
      });
  }, [moment]);
  const momentNote = (shown: Moment) => (
    <MomentNote
      moment={shown}
      bookId={book.id}
      onPlace={visit}
      onDismiss={() => {
        setPanel((now) => (now?.type === "moment" ? null : now));
        void dismiss(shown);
        // The note goes away with its button. A sheet gives the keyboard back first.
        requestAnimationFrame(() => focusOn(passageOf(shown.passage_id)));
      }}
    />
  );

  if (error && !chapter)
    return (
      <div className="mx-auto max-w-[40rem] px-6 pt-28">
        <Problem message={messageOf(error)} onRetry={() => retry()} />
      </div>
    );

  const furthest = place.furthest_seq ?? 1;
  const nextChapter = book.chapters.find((c) => c.ordinal === ordinal + 1);
  const current = book.chapters.find((c) => c.ordinal === ordinal)!;
  // The place of an open question goes on with the reader, but marked words keep theirs.
  const askedAt = (asking: Extract<Panel, { type: "ask" }>) =>
    asking.picked || kept !== null ? asking.seq : (place.current_seq ?? asking.seq);
  // The saved place comes a moment after a jump back. The chapter on the page is a limit too.
  const readingAt = Math.min(place.current_seq ?? 1, current.last_seq);
  const isLater = ({ question }: PastQuestion) =>
    onlyHere === 1 && question.furthest_seq > readingAt;
  const inBook = percentRead(place.furthest_seq, book.passage_count);
  const inChapter = Math.round(
    100 *
      Math.min(
        1,
        Math.max(0, (place.current_seq ?? 1) - current.first_seq) /
          Math.max(1, current.last_seq - current.first_seq),
      ),
  );

  const panelContent = () => {
    if (!panel) return null;
    if (panel.type === "ask") return <Desk key={panel.key} element={desk} />;
    if (panel.type === "past") {
      return (
        <div className="space-y-8 p-6">
          {past.get(panel.anchor)?.map((item) => (
            <PastAnswer
              key={item.event_id}
              item={item}
              later={isLater(item)}
              onCitation={goToCitation}
              open
            />
          ))}
        </div>
      );
    }
    if (panel.type === "moment") return <div className="p-6">{momentNote(panel.moment)}</div>;
    const highlight = highlights?.find((h) => h.id === panel.highlightId);
    return (
      highlight && (
        <NoteEditor
          key={panel.key}
          highlight={highlight}
          keepFor={quiet ? null : { book: book.title, chapter: current.title }}
          sharing={sharing(marks.get(highlight.passage_id) ?? [], toMark(highlight)).flatMap(
            ({ id }) => highlights?.find((h) => h.id === id) ?? [],
          )}
          onPick={openMark}
          onSave={(note) => saveNote(highlight, note)}
          onDelete={() => deleteHighlight(highlight)}
          onClose={() => setPanel(null)}
        />
      )
    );
  };

  const notes: Note[] = [];
  if (hasMargin && chapter) {
    const inMargin = panel?.type === "ask" || panel?.type === "note";
    if (inMargin && passages.some((p) => p.id === panel.anchor)) {
      notes.push({ key: panel.key, passageId: panel.anchor, content: panelContent() });
    }
    if (moment) {
      notes.push({
        key: `moment-${moment.id}`,
        passageId: moment.passage_id,
        // A new note slides to its place. It is not seen before it is there.
        content: (
          <div className="border-sand animate-in fade-in fill-mode-both border-l-2 px-4 py-2 delay-500 duration-700">
            {momentNote(moment)}
          </div>
        ),
      });
    }
    for (const h of highlights ?? []) {
      if (h.note && h.id !== panel?.key && passages.some((p) => p.id === h.passage_id)) {
        notes.push({
          key: h.id,
          passageId: h.passage_id,
          content: (
            <button
              type="button"
              onClick={() => openMark(h.id)}
              className="border-sand hover:bg-leaf w-full rounded-r-lg border-l-2 px-4 py-2 text-left transition-colors"
            >
              <span className="text-sand-text mb-1 flex items-center gap-2 text-sm font-medium">
                <NoteIcon className="size-4" /> Your note
              </span>
              <span lang={languageOf(h.note)} className="line-clamp-6 whitespace-pre-line">
                {h.note}
              </span>
            </button>
          ),
        });
      }
    }
    // The answer that is open in the panel does not stand in the margin too.
    const openAnswer = open && open.panel === panel?.key ? open.answer : null;
    for (const [passageId, items] of past) {
      for (const item of items) {
        if (openAnswer && item.explanation_event_id === openAnswer) continue;
        notes.push({
          key: item.event_id,
          passageId,
          content: <PastAnswer item={item} later={isLater(item)} onCitation={goToCitation} />,
        });
      }
    }
  }

  return (
    <div className="min-h-dvh [overflow-anchor:none]">
      <h1 className="sr-only">{book.title}</h1>
      <p role="status" className="sr-only">
        {moment && `${FRAMES[moment.relation]} Your earlier words are beside the passage.`}
      </p>
      <header
        inert={focus}
        className={`bg-leaf sticky top-0 z-30 flex h-16 items-center gap-0.5 px-1.5 transition-[translate,opacity] duration-500 ease-out sm:gap-1 sm:px-4 lg:px-8 ${focus ? "-translate-y-full opacity-0" : ""}`}
      >
        <Link
          href="/library"
          aria-label="Library"
          title="Back to library"
          className={buttonVariants({ variant: "ghost", className: "px-3 text-sm text-current" })}
        >
          <BackIcon />
          <span className="hidden md:inline">Library</span>
        </Link>
        <span aria-hidden className="bg-rule mx-2 hidden h-7 w-px md:block" />
        <button
          type="button"
          onClick={() => setContents("chapters")}
          aria-label={`Chapters and search. ${book.title}, chapter ${ordinal} of ${book.chapter_count}, ${current.title}`}
          aria-haspopup="dialog"
          aria-expanded={contents === "chapters"}
          title={`View chapters in ${book.title}`}
          className="hover:bg-wash mr-auto flex h-13 min-w-0 flex-col justify-center rounded-lg px-1.5 text-left transition-colors sm:px-3"
        >
          <span className="flex max-w-full items-center gap-1.5">
            <span className="truncate text-sm leading-snug font-semibold sm:text-base">
              {current.title}
            </span>
            <DownIcon className="size-4" />
          </span>
          <span className="text-soft max-w-full truncate text-xs leading-relaxed sm:text-sm">
            <span className="max-[23rem]:hidden">Chapter </span>
            <span className="min-[23rem]:hidden">Ch. </span>
            {ordinal} of {book.chapter_count}
            <span className="hidden sm:inline">, {book.title}</span>
            <span className="sm:hidden">, {inBook}% read</span>
          </span>
        </button>
        <p
          role="status"
          className="text-brick bg-leaf absolute top-full left-2 rounded-b-lg px-3 text-sm not-empty:py-2"
        >
          {saving === "failed" && "Place not saved"}
        </p>
        <span className="text-soft shrink-0 px-3 text-sm tabular-nums max-sm:hidden">
          <span className="hidden lg:inline">{inChapter}% of chapter, </span>
          {inBook}% of book
        </span>
        <Button
          variant="ghost"
          size="icon"
          className="text-current"
          aria-label="Search this book"
          aria-haspopup="dialog"
          aria-expanded={contents === "search"}
          title="Search this book"
          onClick={() => setContents("search")}
        >
          <SearchIcon />
        </Button>
        <TextSettings />
        <Button
          ref={focusButton}
          variant="ghost"
          size="icon"
          className="text-current"
          aria-label="Only the book"
          title="Focus mode"
          onClick={() => {
            setPanel(null);
            setFocus(true);
          }}
        >
          <FocusIcon />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          className="text-current"
          aria-label="Journal of this book"
          onClick={() => setJournalOpen(true)}
        >
          <JournalIcon />
        </Button>
        <Button className="ml-2 hidden px-4 text-sm sm:inline-flex" onClick={askHere}>
          <AskIcon />
          Ask Mitro
        </Button>
        <span
          role="progressbar"
          aria-label="Chapter progress"
          aria-valuenow={inChapter}
          className="bg-rule absolute inset-x-0 bottom-0 h-0.5"
        >
          <span
            className="bg-voice absolute inset-x-0 bottom-0 h-[3px] origin-left transition-[scale] duration-700 ease-out"
            style={{ scale: `${inChapter / 100} 1` }}
          />
        </span>
        {quiet && (
          <button
            type="button"
            onClick={() => setJournalOpen(true)}
            className="bg-wash hover:bg-aqua text-small absolute inset-x-0 top-full flex min-h-9 items-center justify-center gap-2 px-4 transition-colors"
          >
            <span className="font-medium">Without memory</span>
            <span className="underline underline-offset-4">Change</span>
          </button>
        )}
      </header>
      {focus && (
        <Button
          autoFocus
          variant="outline"
          size="icon"
          aria-label="Show the tools again"
          title="Exit focus mode (Esc)"
          className="bg-paper fixed top-[max(0.75rem,env(safe-area-inset-top))] right-3 z-30"
          onClick={() => setFocus(false)}
        >
          <CloseIcon />
        </Button>
      )}

      {/* The page and its margin stand together in the middle of the window. */}
      <div
        style={page.style as CSSProperties}
        className={
          hasMargin
            ? "grid grid-cols-[minmax(0,var(--reading-width))_23rem] justify-center gap-16 px-8"
            : "mx-auto max-w-[calc(var(--reading-width)+3rem)] px-6"
        }
      >
        <main className="min-h-[calc(100dvh-4rem)] min-w-0 pt-10 pb-36 md:pt-16">
          {kept !== null && (
            <div
              role="status"
              data-lower={quiet || undefined}
              className="bg-leaf rise sticky top-18 z-20 mb-8 rounded-lg px-4 pt-3 pb-1 shadow-(--lift) data-lower:top-28"
            >
              <p>Your place in the book is kept.</p>
              <div className="-ml-3 flex flex-wrap">
                <Button
                  variant="ghost"
                  className="text-ink px-3"
                  onClick={() => {
                    setKept(null);
                    goTo(kept, undefined, false);
                  }}
                >
                  Go to your place
                </Button>
                <Button variant="ghost" className="text-ink px-3" onClick={readOnHere}>
                  Read on from here
                </Button>
              </div>
            </div>
          )}
          {chapter ? (
            <>
              <div ref={text} lang="en" className="book-text">
                <ChapterText
                  passages={passages}
                  marks={marks}
                  asked={asked}
                  openedAt={focus ? null : openedAt}
                  stopAfter={stopAfter}
                  noticedAt={moment?.passage_id ?? null}
                  noticed={moment ? FRAMES[moment.relation] : ""}
                  onNoticed={openMoment}
                  onMark={openMark}
                  onAsked={openPast}
                />
              </div>
              <footer className="border-rule mt-20 border-t pt-10">
                <Reflection
                  key={chapter.id}
                  bookId={book.id}
                  passageId={passages.at(-1)!.id}
                  sessionId={sessionId}
                  keepFor={quiet ? null : { book: book.title, chapter: current.title }}
                />
                <div className="mt-10">
                  {nextChapter ? (
                    <Button
                      size="lg"
                      className="h-auto min-h-13 max-w-full py-3 text-left whitespace-normal"
                      onClick={() => openChapter(nextChapter, "read")}
                    >
                      Next: {nextChapter.title}
                    </Button>
                  ) : (
                    <EndOfBook
                      done={place.completed_at !== null}
                      onDone={() => {
                        setKept(null);
                        // The reader says it. A long "read" step counts as a jump to the server.
                        moveTo(passages.at(-1)!.id, "marked_read");
                      }}
                    />
                  )}
                </div>
              </footer>
            </>
          ) : (
            <Loading label="Opening the chapter" form="page" />
          )}
        </main>
        {hasMargin &&
          (notes.length ? (
            <Margin notes={notes} active={panel?.key ?? null} text={text} />
          ) : (
            chapter && (
              <aside className="border-rule sticky top-32 mt-16 max-w-72 self-start border-l pl-6">
                <p className="text-voice flex items-center gap-2 text-sm font-medium">
                  <HighlightIcon className="size-4" /> Reading tools
                </p>
                <p className="text-soft mt-2 text-sm leading-relaxed text-pretty">
                  Select text to highlight, take notes, translate or ask for an explanation.
                </p>
              </aside>
            )
          ))}
      </div>

      {panel?.type === "ask" &&
        createPortal(
          <Companion
            key={panel.key}
            bookId={book.id}
            sessionId={sessionId}
            picked={panel.picked}
            preset={panel.preset}
            reach={{
              seq: askedAt(panel),
              furthest,
              here: chapterOf(book, askedAt(panel)).title,
              read: furthest < book.passage_count ? chapterOf(book, furthest).title : null,
              only: onlyHere === 1,
              onOnly: (only) => setOnlyHere(only ? 1 : 0),
              onRead: markRead,
            }}
            onAnswer={(answer) => {
              setOpen({ panel: panel.key, answer });
              if (answer) void refreshQuestions();
            }}
            onCitation={goToCitation}
            onClose={() => setPanel(null)}
          />,
          desk,
        )}

      <SelectionBar root={text} passages={passages} onAction={onSelection} />
      <Contents
        book={book}
        current={ordinal}
        furthest={furthest}
        mode={contents}
        onClose={() => setContents(null)}
        onChapter={(next) => openChapter(next, "jump")}
        onPassage={(seq) => goTo(seq)}
      />
      <BookJournal
        book={book}
        side={tablet ? "right" : "bottom"}
        open={journalOpen}
        onOpenChange={setJournalOpen}
        quiet={quiet}
        onQuiet={setQuiet}
        sessionId={sessionId}
        limit={
          onlyHere === 1 && readingAt < furthest
            ? { here: book.id, up_to_seq: String(place.current_seq ?? 1) }
            : null
        }
        onPassage={(seq) => {
          setJournalOpen(false);
          visit(seq);
        }}
      />

      <AskBar hidden={focus} onClick={askHere} />
      <Sheet open={!hasMargin && panel !== null} onOpenChange={(open) => !open && setPanel(null)}>
        <SheetContent
          side={tablet ? "right" : "bottom"}
          showCloseButton={panel?.type === "past" || panel?.type === "moment"}
        >
          <SheetTitle className="sr-only">
            {panel?.type === "note" ? "Your note" : "Mitro"}
          </SheetTitle>
          {!hasMargin && panelContent()}
        </SheetContent>
      </Sheet>
    </div>
  );
}

function passageOf(id: string) {
  return document.querySelector<HTMLElement>(`[data-passage="${id}"]`);
}

/** The place of the question panel on the page. */
function Desk({ element }: { element: HTMLElement }) {
  const place = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    place.current!.append(element);
    element.querySelector("textarea")?.focus({ preventScroll: true });
  }, [element]);
  return <div ref={place} />;
}

/**
 * On a phone, the way to a question. It is a bar with a ground of its own, so no words stand behind
 * it, and it goes down while the reader reads on.
 */
function AskBar({ hidden, onClick }: { hidden: boolean; onClick: () => void }) {
  const [away, setAway] = useState(false);
  useEffect(() => {
    let from = window.scrollY;
    const look = () => {
      const by = window.scrollY - from;
      if (Math.abs(by) < 12) return;
      from = window.scrollY;
      if (Math.abs(by) > window.innerHeight / 2) return setAway(false); // A jump is not reading.
      const end = from + window.innerHeight > document.documentElement.scrollHeight - 80;
      setAway(by > 0 && !end);
    };
    window.addEventListener("scroll", look, { passive: true });
    return () => window.removeEventListener("scroll", look);
  }, []);
  return (
    <div
      inert={hidden}
      className={`bg-leaf border-rule fixed inset-x-0 bottom-0 z-20 flex items-center justify-between gap-3 border-t px-4 pt-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] transition-[translate] duration-500 ease-out has-focus-visible:translate-y-0 sm:hidden ${hidden || away ? "translate-y-full" : ""}`}
    >
      <p className="text-soft text-xs leading-snug text-pretty">
        Select text to highlight, explain or translate.
      </p>
      <Button className="px-4 text-sm" onClick={onClick}>
        <AskIcon />
        Ask Mitro
      </Button>
    </div>
  );
}

/** The passage at the reading line, and how far the line is into it. */
function lineAtEye(root: HTMLElement | null) {
  const line = window.innerHeight * READ_LINE;
  let found: HTMLElement | null = null;
  for (const element of root?.querySelectorAll<HTMLElement>("[data-passage]") ?? []) {
    if (element.getBoundingClientRect().top > line) break;
    found = element;
  }
  if (!found) return null;
  const box = found.getBoundingClientRect();
  return { seq: found.dataset.seq!, share: (line - box.top) / box.height, top: window.scrollY };
}

function EndOfBook({ done, onDone }: { done: boolean; onDone: () => void }) {
  return done ? (
    <p className="display text-page rise">You have read the whole book.</p>
  ) : (
    <Button size="lg" onClick={onDone}>
      I have finished this book
    </Button>
  );
}

function PastAnswer({
  item,
  later,
  onCitation,
  open: startOpen = false,
}: {
  item: PastQuestion;
  /** The answer uses pages after this place, and the reader wants to stay "only up to here". */
  later: boolean;
  onCitation: (citation: Citation) => void;
  open?: boolean;
}) {
  const [open, setOpen] = useState(startOpen);
  const [revealed, setRevealed] = useState(false);
  const { question, explanation, explanation_event_id } = item;
  if (!explanation || !explanation_event_id) return null;
  if (later && !revealed) {
    return (
      <div>
        <p className="text-soft text-small">
          You asked something here later in your reading. The question and the answer can tell what
          comes next.
        </p>
        <button type="button" onClick={() => setRevealed(true)} className="link tap mt-1">
          Show it
        </button>
      </div>
    );
  }
  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="group border-aqua-line hover:bg-leaf w-full rounded-r-lg border-l-2 px-4 py-2 text-left transition-colors"
      >
        <span className="text-voice mb-1 flex items-center gap-2 text-sm font-medium">
          <AskIcon className="size-4" /> Mitro <DownIcon className="ml-auto size-4" />
        </span>
        <span
          lang={languageOf(question.question)}
          className="block group-hover:underline group-hover:underline-offset-4"
        >
          {question.question}
        </span>
        <span lang={explanation.answer_language} className="font-book text-voice mt-1 line-clamp-3">
          {explanation.answer}
        </span>
      </button>
    );
  }
  return (
    <div>
      {startOpen ? (
        <p lang={languageOf(question.question)} className="mb-2 font-medium">
          {question.question}
        </p>
      ) : (
        <button
          type="button"
          lang={languageOf(question.question)}
          onClick={() => setOpen(false)}
          className="mb-2 block text-left font-medium"
        >
          {question.question}
        </button>
      )}
      <AnswerView
        onCitation={onCitation}
        shown={{
          ...explanation,
          id: explanation_event_id,
          language: explanation.answer_language,
          memories: item.memories,
        }}
      />
    </div>
  );
}

function chapterOf(book: BookWithChapters, seq: number): ChapterRef {
  return book.chapters.find((c) => c.first_seq <= seq && seq <= c.last_seq) ?? book.chapters[0];
}
