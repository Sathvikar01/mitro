"use client";

import type { CSSProperties } from "react";

import { MinusIcon, PlusIcon, TypeIcon } from "@/components/icons";
import { ThemeChoice } from "@/components/theme-choice";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTitle, PopoverTrigger } from "@/components/ui/popover";
import { useStored } from "@/lib/stored";

const SIZES = [1.0625, 1.1875, 1.3125, 1.5, 1.75, 2.125];
const SPACES = [1.45, 1.65, 1.9];
const WIDTHS = ["28em", "34em", "42em"];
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
      "--reading-width": WIDTHS[now.width],
      "--reading-face": FACES[now.face],
    } as CSSProperties,
  };
}

export function TextSettings() {
  const page = useReadingPage();
  return (
    <Popover>
      <PopoverTrigger
        render={
          <Button
            variant="ghost"
            size="icon"
            className="text-current"
            aria-label="Text and page colour"
          />
        }
      >
        <TypeIcon className="size-6" />
      </PopoverTrigger>
      <PopoverContent className="w-[min(21rem,calc(100vw-1.5rem))] space-y-5">
        <PopoverTitle className="sr-only">Text and page colour</PopoverTitle>
        <div className="flex items-center justify-between">
          <span id="size-label" className="font-medium">
            Text size
          </span>
          <span role="group" aria-labelledby="size-label" className="flex items-center gap-2">
            <Button
              variant="outline"
              size="icon"
              aria-label="Smaller text"
              disabled={page.size === 0}
              onClick={() => page.setSize(page.size - 1)}
            >
              <MinusIcon />
            </Button>
            <Button
              variant="outline"
              size="icon"
              aria-label="Larger text"
              disabled={page.size === SIZES.length - 1}
              onClick={() => page.setSize(page.size + 1)}
            >
              <PlusIcon />
            </Button>
          </span>
        </div>
        <Choice
          name="Typeface"
          value={page.face}
          onChoose={page.setFace}
          options={[
            <span key="serif" className="font-book text-lg">
              Serif
            </span>,
            "Sans",
          ]}
        />
        <Choice
          name="Line spacing"
          value={page.space}
          onChoose={page.setSpace}
          options={["Close", "Normal", "Open"]}
        />
        <Choice
          name="Line length"
          value={page.width}
          onChoose={page.setWidth}
          options={["Short", "Normal", "Long"]}
        />
        <ThemeChoice />
      </PopoverContent>
    </Popover>
  );
}

function Choice({
  name,
  value,
  options,
  onChoose,
}: {
  name: string;
  value: number;
  options: React.ReactNode[];
  onChoose: (value: number) => void;
}) {
  return (
    <fieldset>
      <legend className="mb-2 font-medium">{name}</legend>
      <div className="border-field grid auto-cols-fr grid-flow-col rounded-lg border p-1">
        {options.map((option, index) => (
          <label
            key={index}
            className="has-checked:bg-aqua has-checked:ring-voice hover:not-has-checked:bg-wash has-focus-visible:outline-ring relative flex h-10 cursor-pointer items-center justify-center rounded-md transition-colors duration-300 has-checked:text-[#14302f] has-checked:ring-2 has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
          >
            <input
              type="radio"
              name={name}
              className="absolute inset-0 cursor-pointer opacity-0"
              checked={value === index}
              onChange={() => onChoose(index)}
            />
            {option}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
