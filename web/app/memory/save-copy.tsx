"use client";

import { type FormEvent, useMemo, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";

import { Loading, Problem } from "@/components/loading";
import { Button } from "@/components/ui/button";
import { ChoiceCard } from "@/components/ui/choice-card";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { getFile, messageOf } from "@/lib/api";
import { bookNames } from "@/lib/books";
import type { Edition } from "@/lib/types";

/** How far the pages can look into each book. */
type UpTo = "read" | "here";
/** A book of the archive. The pages without a book have no id. */
type Saved = (Edition | { [K in keyof Edition]: null }) & { pages: number };

const LIMITS: Record<UpTo, { title: string; what: string }> = {
  read: { title: "As far as you have read", what: "All your pages from each book" },
  here: { title: "Only up to where you are now", what: "Nothing that you wrote after that" },
};
const pagesOf = (count: number) => `${count} ${count === 1 ? "page" : "pages"}`;

/** The reader takes a copy of the journal with them, as files that need no internet. */
export function SaveCopy() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button variant="outline" onClick={() => setOpen(true)}>
        Save a copy
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <Choose onDone={() => setOpen(false)} />
        </DialogContent>
      </Dialog>
    </>
  );
}

function Choose({ onDone }: { onDone: () => void }) {
  const [upTo, setUpTo] = useState<UpTo>("read");
  // The books that the reader does not want. So a new book is in the copy.
  const [out, setOut] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const { data, error, mutate } = useSWR<Saved[]>(`/memories/archive?up_to=${upTo}`, {
    keepPreviousData: true,
  });
  const names = useMemo(
    () => bookNames((data ?? []).filter((book): book is Edition & Saved => book.id !== null)),
    [data],
  );
  const chosen = (data ?? []).filter(({ id }) => !out.includes(id ?? ""));
  const count = chosen.reduce((sum, { pages }) => sum + pages, 0);

  async function save(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    try {
      const file = await getFile("/memories/archive", {
        book_ids: chosen.flatMap(({ id }) => id ?? []),
        without_book: chosen.some(({ id }) => id === null),
        up_to: upTo,
      });
      download(file, `mitro-journal-${new Date().toLocaleDateString("en-CA")}.zip`);
      toast("Your copy is saved");
      onDone();
    } catch (problem) {
      toast.error(messageOf(problem));
      setSaving(false);
    }
  }
  return (
    <form onSubmit={save} className="contents">
      <DialogHeader>
        <DialogTitle>Save a copy of your journal</DialogTitle>
        <DialogDescription>
          You get a zip file with one text file for each page. The files are in Markdown and need no
          internet. Pages that you set aside, and how you like your answers, are not in it.
        </DialogDescription>
      </DialogHeader>
      {!data &&
        (error ? (
          <Problem message={messageOf(error)} onRetry={() => void mutate()} />
        ) : (
          <Loading label="Counting your pages" />
        ))}
      {data?.length === 0 && upTo === "read" ? (
        <p role="status">Your journal has no pages to save yet.</p>
      ) : (
        data && (
          <>
            <fieldset>
              <legend className="text-soft text-small">How far into each book?</legend>
              <div className="mt-1.5 grid gap-2">
                {(Object.keys(LIMITS) as UpTo[]).map((one) => (
                  <ChoiceCard
                    key={one}
                    name="up-to"
                    checked={upTo === one}
                    onChange={() => setUpTo(one)}
                    {...LIMITS[one]}
                  />
                ))}
              </div>
            </fieldset>
            {data.length > 0 && (
              <fieldset>
                <legend className="text-soft text-small">Which books?</legend>
                <div className="mt-1.5 grid gap-2">
                  {data.map(({ id, pages }) => (
                    <ChoiceCard
                      key={id}
                      type="checkbox"
                      title={names.get(id ?? "") ?? "Without a book"}
                      what={pagesOf(pages)}
                      checked={!out.includes(id ?? "")}
                      onChange={({ target }) =>
                        setOut((now) =>
                          target.checked ? now.filter((one) => one !== id) : [...now, id ?? ""],
                        )
                      }
                    />
                  ))}
                </div>
              </fieldset>
            )}
            <p role="status" className="tabular-nums">
              {count > 0 ? `${pagesOf(count)} in your copy` : "Nothing is chosen"}
            </p>
          </>
        )
      )}
      <DialogFooter>
        <DialogClose render={<Button type="button" variant="outline" />}>Close</DialogClose>
        {count > 0 && (
          <Button type="submit" disabled={saving}>
            {saving ? "Saving…" : "Save the files"}
          </Button>
        )}
      </DialogFooter>
    </form>
  );
}

function download(file: Blob, name: string) {
  const address = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = address;
  link.download = name;
  link.click();
  // The browser reads the file after the click.
  setTimeout(() => URL.revokeObjectURL(address), 60_000);
}
