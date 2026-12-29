"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type RefObject, useRef, useState } from "react";

import { UploadIcon } from "@/components/icons";
import { keepPath } from "@/components/keep-guest";
import { Button } from "@/components/ui/button";
import { Refusal } from "@/components/ui/refusal";
import { Waterline } from "@/components/voice/waterline";
import { useAccount } from "@/lib/account";
import { send } from "@/lib/api";
import type { Book } from "@/lib/types";
import { fill, useWords } from "@/lib/words";
import { LIBRARY, SHARED } from "@/lib/words/pages";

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
  const path = usePathname();
  const account = useAccount();
  const { t, lang } = useWords(LIBRARY);
  const { t: shared } = useWords(SHARED);
  const [busy, setBusy] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const [tooLarge, setTooLarge] = useState(false);
  const [problem, setProblem] = useState<unknown>(null);

  async function take(file: File | undefined) {
    if (!file || busy) return;
    setProblem(null);
    setTooLarge(file.size > MAX_BYTES);
    if (file.size > MAX_BYTES) return;
    setBusy(file.name);
    try {
      const form = new FormData();
      form.append("file", file);
      const { book } = await send<{ book: Book }>("POST", "/books", { form });
      onImported();
      router.push(`/read/${book.id}`);
    } catch (error) {
      setProblem(error);
      setBusy(null);
    }
  }

  const box = `border-field/70 data-[over=true]:bg-wash data-[over=true]:border-voice bg-leaf/50 flex items-center justify-center rounded-xl border border-dashed transition-colors ${compact ? "flex-wrap gap-x-4 gap-y-2 px-6 py-7" : "flex-col gap-4 p-6 text-center sm:p-10"}`;
  const failed = tooLarge || problem !== null;
  const hidden = compact && !busy && !failed ? "max-md:hidden" : "";
  if (account.status === "in" && account.guest)
    return (
      <section lang={lang} aria-label={t.own} className={`${box} ${hidden}`}>
        <p className="text-pretty">
          {t.needAccount}{" "}
          <Link href={keepPath(path)} className="link tap font-medium">
            {shared.createAccount}
          </Link>
        </p>
      </section>
    );
  return (
    <section
      lang={lang}
      aria-label={t.own}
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
      className={`${box} ${hidden}`}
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
          <p className="text-small mt-3">{fill(t.finding, { name: busy })}</p>
        </div>
      ) : (
        <>
          <UploadIcon className="text-voice" />
          <div>
            <h2 className={compact ? "font-medium" : "display text-title"}>
              {over ? t.dropNow : compact ? t.drop : t.own}
            </h2>
            <p className="text-soft text-small text-pretty">{t.formats}</p>
          </div>
          {!compact && <Button onClick={() => input.current?.click()}>{t.chooseFile}</Button>}
        </>
      )}
      {failed && (
        <div ref={showFeedback} className="max-w-[40rem] scroll-mb-24 text-sm wrap-anywhere">
          {tooLarge ? (
            <p role="alert" className="text-brick">
              {t.tooLarge}
            </p>
          ) : (
            <Refusal error={problem} />
          )}
        </div>
      )}
    </section>
  );
}
