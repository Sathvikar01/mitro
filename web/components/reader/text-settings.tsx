"use client";

import { ALargeSmall, Minus, Plus } from "lucide-react";
import { useTheme } from "next-themes";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTitle, PopoverTrigger } from "@/components/ui/popover";
import { useStored } from "@/lib/stored";

const SIZES = [1.0625, 1.1875, 1.3125, 1.5, 1.75];

export function useReadingSize() {
  const [stored, setStep] = useStored("reading-size", 1);
  const step = Math.min(SIZES.length - 1, Math.max(0, Math.round(stored)));
  return { size: `${SIZES[step]}rem`, step, setStep };
}

export function TextSettings() {
  const { step, setStep } = useReadingSize();
  const { theme, setTheme } = useTheme();
  return (
    <Popover>
      <PopoverTrigger
        render={<Button variant="ghost" size="icon-lg" aria-label="Text size and colours" />}
      >
        <ALargeSmall className="size-5" />
      </PopoverTrigger>
      <PopoverContent align="end" className="w-64 gap-0 p-4 text-base">
        <PopoverTitle className="sr-only">Text size and colours</PopoverTitle>
        <div className="flex items-center justify-between">
          <span id="size-label">Text size</span>
          <span role="group" aria-labelledby="size-label" className="flex items-center gap-1">
            <Button
              variant="outline"
              size="icon-lg"
              aria-label="Smaller text"
              disabled={step === 0}
              onClick={() => setStep(step - 1)}
            >
              <Minus />
            </Button>
            <Button
              variant="outline"
              size="icon-lg"
              aria-label="Larger text"
              disabled={step === SIZES.length - 1}
              onClick={() => setStep(step + 1)}
            >
              <Plus />
            </Button>
          </span>
        </div>
        <fieldset className="mt-4">
          <legend className="sr-only">Colours</legend>
          {[
            ["light", "Light"],
            ["dark", "Dark"],
            ["system", "Same as this device"],
          ].map(([id, name]) => (
            <label key={id} className="flex cursor-pointer items-center gap-2 py-1.5">
              <input
                type="radio"
                name="theme"
                className="accent-peacock size-4"
                checked={theme === id}
                onChange={() => setTheme(id)}
              />
              {name}
            </label>
          ))}
        </fieldset>
      </PopoverContent>
    </Popover>
  );
}
