"use client";

import { FileUp } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { messageOf, send } from "@/lib/api";
import type { Book } from "@/lib/types";

const MAX_BYTES = 4 * 1024 * 1024;

export function ImportBook({ onImported }: { onImported: () => void }) {
  const input = useRef<HTMLInputElement>(null);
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
      className="border-input data-[over=true]:bg-peacock-wash mt-14 rounded-lg border border-dashed px-6 py-7"
    >
      <h2 className="font-book text-2xl">Bring your own book</h2>
      <p className="mt-1 max-w-[52ch] text-pretty">
        Drop an EPUB, a PDF with real text, or a plain text file here. The limit is 4 MB. Only you
        can see the books you import.
      </p>
      <input
        ref={input}
        type="file"
        accept=".epub,.pdf,.txt,application/epub+zip,application/pdf,text/plain"
        className="sr-only"
        tabIndex={-1}
        aria-label="Book file"
        onChange={(event) => {
          void take(event.target.files?.[0]);
          event.target.value = "";
        }}
      />
      <Button
        variant="outline"
        size="lg"
        className="bg-page mt-4 h-11 text-base"
        disabled={busy !== null}
        onClick={() => input.current?.click()}
      >
        <FileUp />
        {busy ? "Preparing your book…" : "Choose a file"}
      </Button>
      {busy && (
        <p role="status" className="text-ink-soft mt-3">
          Finding the chapters in {busy}. A long book can take half a minute.
        </p>
      )}
      {problem && (
        <p role="alert" className="text-madder mt-3">
          {problem}
        </p>
      )}
    </section>
  );
}
