"use client";

import type { CSSProperties } from "react";

import { MinusIcon, PlusIcon, TypeIcon } from "@/components/icons";
import { ThemeChoice } from "@/components/theme-choice";
import { Button } from "@/components/ui/button";
import { SegmentedChoice } from "@/components/ui/segmented-choice";
import { Popover, PopoverContent, PopoverTitle, PopoverTrigger } from "@/components/ui/popover";
import { Tooltip } from "@/components/ui/tooltip";
import { useMedia, useStored } from "@/lib/stored";
import { fill, useWords } from "@/lib/words";
import { READER } from "@/lib/words/reader";

/** From here on, the bar above the book has room for words beside its icons. */
export const WORDED = "(min-width: 68.75rem)";
/** The look of a control in that bar: an icon, and on a wide screen also its name. */
export const WORDED_CLASS = "text-current min-[68.75rem]:w-auto min-[68.75rem]:px-3 text-sm";

const SIZES = [1.0625, 1.1875, 1.3125, 1.5, 1.75, 2.125];
const SPACES = [1.45, 1.65, 1.9];
/** In letters of the book: about 56, 66 and 81 on a line. */
const WIDTHS = [22, 26, 32];
const FACES = ["var(--font-book)", "var(--font-sans)"];

const step = (stored: number, all: unknown[]) =>
  Math.min(all.length - 1, Math.max(0, Math.round(stored)));

/** How the page of the book looks on this device. */
export function useReadingPage() {
  const [size, setSize] = useStored("reading-size", 1);
  const [space, setSpace] = useStored("reading-space", 1);
  const [width, setWidth] = useStored("reading-width", 1);
  const [face, setFace] = useStored("reading-face", 0);
  const now = {
    size: step(size, SIZES),
    space: step(space, SPACES),
    width: step(width, WIDTHS),
    face: step(face, FACES),
  };
  return {
    ...now,
    setSize,
    setSpace,
    setWidth,
    setFace,
    /** Another key means that the lines of the page break at other places. */
    key: Object.values(now).join("-"),
    style: {
      "--reading-size": `${SIZES[now.size]}rem`,
      "--reading-space": SPACES[now.space],
      // Not in "em": the words after the chapter have their own size, and the same edges.
      "--reading-width": `${WIDTHS[now.width] * SIZES[now.size]}rem`,
      "--reading-face": FACES[now.face],
    } as CSSProperties,
  };
}

export function TextSettings() {
  const page = useReadingPage();
  const { t, lang } = useWords(READER);
  // The names in the other scripts are longer. They stand above the choices.
  const row = useMedia("(min-width: 26rem)") && lang === "en";
  const worded = useMedia(WORDED);
  return (
    <Popover>
      <Tooltip name={t.textLong} lang={lang} off={worded}>
        <PopoverTrigger
          render={
            <Button
              variant="ghost"
              size="icon"
              lang={lang}
              className={WORDED_CLASS}
              aria-label={t.textLong}
            />
          }
        >
          <TypeIcon className="size-6" />
          <span className="hidden min-[68.75rem]:inline">{t.text}</span>
        </PopoverTrigger>
      </Tooltip>
      <PopoverContent lang={lang} className="space-y-3 max-sm:w-full sm:w-[26rem]">
        <PopoverTitle className="font-book text-2xl">{t.settings}</PopoverTitle>
        <div className="flex items-center justify-between">
          <span id="size-label">{t.size}</span>
          <span role="group" aria-labelledby="size-label" className="flex items-center gap-2">
            <Button
              variant="outline"
              size="icon"
              aria-label={t.smaller}
              disabled={page.size === 0}
              onClick={() => page.setSize(page.size - 1)}
            >
              <MinusIcon />
            </Button>
            <output className="text-soft min-w-12 text-center text-sm tabular-nums">
              {fill(t.sizeOf, { n: page.size + 1, count: SIZES.length })}
            </output>
            <Button
              variant="outline"
              size="icon"
              aria-label={t.larger}
              disabled={page.size === SIZES.length - 1}
              onClick={() => page.setSize(page.size + 1)}
            >
              <PlusIcon />
            </Button>
          </span>
        </div>
        <SegmentedChoice
          row={row}
          name="face"
          legend={t.face}
          value={page.face}
          onChoose={page.setFace}
          options={[
            { id: 0, label: <span className="font-book">{t.serif}</span> },
            { id: 1, label: t.sans },
          ]}
        />
        <SegmentedChoice
          row={row}
          name="space"
          legend={t.spacing}
          value={page.space}
          onChoose={page.setSpace}
          options={[t.tight, t.normal, t.open].map((label, id) => ({ id, label }))}
        />
        <SegmentedChoice
          row={row}
          name="width"
          legend={t.width}
          value={page.width}
          onChoose={page.setWidth}
          options={[t.short, t.normal, t.long].map((label, id) => ({ id, label }))}
        />
        <ThemeChoice row={row} />
      </PopoverContent>
    </Popover>
  );
}
