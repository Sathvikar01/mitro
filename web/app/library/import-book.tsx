"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { UploadIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Waterline } from "@/components/voice/waterline";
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
      className="bg-wash data-[over=true]:bg-aqua grid gap-x-16 gap-y-6 rounded-xl p-6 transition-colors duration-300 data-[over=true]:text-[#14302f] sm:p-10 md:grid-cols-[1fr_auto] md:items-center"
    >
      <div>
        <h2 className="display text-title">Bring your own book</h2>
        <p className="mt-2 max-w-[52ch] text-pretty">
          Drop an EPUB, a PDF with real text, or a plain text file here. The limit is 4 MB. Only you
          can see the books you import.
        </p>
      </div>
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
      <Button size="lg" disabled={busy !== null} onClick={() => input.current?.click()}>
        <UploadIcon />
        {busy ? "Preparing your book…" : "Choose a file"}
      </Button>
      {busy && (
        <div role="status" className="md:col-span-2">
          <Waterline line={{ mode: "thinking" }} />
          <p className="mt-3">
            Finding the chapters in {busy}. A long book can take half a minute.
          </p>
        </div>
      )}
      {problem && (
        <p role="alert" className="text-brick md:col-span-2">
          {problem}
        </p>
      )}
    </section>
  );
}
