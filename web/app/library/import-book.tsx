"use client";

import { useRouter } from "next/navigation";
import { type RefObject, useRef, useState } from "react";

import { UploadIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Waterline } from "@/components/voice/waterline";
import { messageOf, send } from "@/lib/api";
import type { Book } from "@/lib/types";

const MAX_BYTES = 4 * 1024 * 1024;

// The reader may have chosen the file in the header, a long way from the drop area.
const showFeedback = (element: HTMLElement | null) => element?.scrollIntoView({ block: "nearest" });

export function ImportBook({
  onImported,
  fileRef,
  compact = false,
}: {
  onImported: () => void;
  fileRef?: RefObject<HTMLInputElement | null>;
  /** The page has its own button, so this is only a place to drop a file and to see its progress. */
  compact?: boolean;
}) {
  const ownInput = useRef<HTMLInputElement>(null);
  const input = fileRef ?? ownInput;
  const router = useRouter();
  const [busy, setBusy] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function take(file: File | undefined) {
    if (!file || busy) return;
    if (file.size > MAX_BYTES) {
      setProblem("This file is larger than 4 MB. Choose a smaller file.");
      return;
    }
    setBusy(file.name);
    setProblem(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const { book } = await send<{ book: Book }>("POST", "/books", { form });
      onImported();
      router.push(`/read/${book.id}`);
    } catch (error) {
      setProblem(messageOf(error));
      setBusy(null);
    }
  }

  return (
    <section
      aria-label="Import a book"
      data-over={over}
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event) => {
        event.preventDefault();
        setOver(false);
        void take(event.dataTransfer.files[0]);
      }}
      className={`border-field/70 data-[over=true]:bg-wash data-[over=true]:border-voice bg-leaf/50 flex items-center justify-center rounded-xl border border-dashed transition-colors ${compact ? "flex-wrap gap-x-4 gap-y-2 px-6 py-7" : "flex-col gap-4 p-6 text-center sm:p-10"} ${compact && !busy && !problem ? "max-md:hidden" : ""}`}
    >
      <input
        ref={input}
        type="file"
        accept=".epub,.pdf,.txt,application/epub+zip,application/pdf,text/plain"
        className="sr-only"
        tabIndex={-1}
        disabled={busy !== null}
        aria-label="Book file"
        onChange={(event) => {
          void take(event.target.files?.[0]);
          event.target.value = "";
        }}
      />
      {busy ? (
        <div
          ref={showFeedback}
          role="status"
          className="w-full max-w-[32rem] scroll-mb-24 wrap-anywhere"
        >
          <Waterline line={{ mode: "thinking" }} />
          <p className="text-small mt-3">
            Finding chapters in {busy}. A long book can take half a minute.
          </p>
        </div>
      ) : (
        <>
          <UploadIcon className="text-voice" />
          <div>
            <h2 className={compact ? "font-medium" : "display text-title"}>
              {over ? "Drop to add" : compact ? "Drop a book here" : "Bring your own book"}
            </h2>
            <p className="text-soft text-small text-pretty">
              EPUB, TXT, or a PDF with selectable text, up to 4 MB. Only you can see it.
            </p>
          </div>
          {!compact && <Button onClick={() => input.current?.click()}>Choose a file</Button>}
        </>
      )}
      {problem && (
        <p
          ref={showFeedback}
          role="alert"
          className="text-brick max-w-[40rem] scroll-mb-24 text-sm wrap-anywhere"
        >
          {problem}
        </p>
      )}
    </section>
  );
}
