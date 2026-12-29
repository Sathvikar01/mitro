"use client";

import { Combobox } from "@base-ui/react/combobox";
import { useMemo } from "react";

import { CheckIcon, DownIcon } from "@/components/icons";
import { FIELD } from "@/components/ui/input";
import { searchable } from "@/lib/search";
import { type Zone, zoneList, zoneName } from "@/lib/today";
import { cn } from "@/lib/utils";
import { useWords } from "@/lib/words";
import { SETTINGS } from "@/lib/words/pages";

/** Some 400 places: the reader types a few letters. The place of this device stands first. */
export function TimeZone({
  id,
  value,
  device,
  onChange,
}: {
  id: string;
  value: string;
  device: string;
  onChange: (zone: string) => void;
}) {
  const { t, lang } = useWords(SETTINGS);
  const zones = useMemo(() => zoneList(device, value), [device, value]);
  const chosen = zones.find(({ label }) => label === zoneName(value)) ?? null;
  return (
    <Combobox.Root
      items={zones}
      value={chosen}
      // An empty field is a reader who types a new place, so it changes nothing.
      onValueChange={(zone: Zone | null) => {
        if (zone && zone.label !== chosen?.label) onChange(zone.value);
      }}
      itemToStringLabel={({ label }: Zone) => label}
      isItemEqualToValue={(a: Zone, b: Zone) => a.label === b.label}
      // The old name of a place finds it too.
      filter={(zone: Zone, words: string) =>
        searchable(`${zone.label} ${zone.value.replaceAll("_", " ")}`).includes(
          searchable(words.trim()),
        )
      }
      autoHighlight
    >
      <Combobox.InputGroup className="relative sm:max-w-xs">
        <Combobox.Input
          id={id}
          className={cn(FIELD, "h-12 truncate pr-11 pl-3.5")}
          onFocus={(event) => event.currentTarget.select()}
        />
        <Combobox.Trigger
          aria-label={t.zone}
          className="absolute inset-y-0 right-0 grid w-11 cursor-pointer items-center justify-end rounded-lg pr-3.5"
        >
          <DownIcon className="text-soft" />
        </Combobox.Trigger>
      </Combobox.InputGroup>
      <Combobox.Portal>
        <Combobox.Positioner sideOffset={4} collisionPadding={12} className="z-50">
          <Combobox.Popup className="bg-leaf text-ink border-rule max-h-[min(20rem,var(--available-height))] w-(--anchor-width) overflow-y-auto overscroll-contain rounded-lg border p-1 shadow-(--lift) outline-none">
            <Combobox.Empty lang={lang} className="text-soft px-3 py-2.5 empty:hidden">
              {t.zoneNone}
            </Combobox.Empty>
            <Combobox.List>
              {(zone: Zone) => (
                <Combobox.Item
                  key={zone.label}
                  value={zone}
                  className="data-highlighted:bg-wash flex min-h-11 cursor-pointer items-center justify-between gap-3 rounded-md px-3 outline-none"
                >
                  {zone.label}
                  <Combobox.ItemIndicator>
                    <CheckIcon className="text-voice size-4" />
                  </Combobox.ItemIndicator>
                </Combobox.Item>
              )}
            </Combobox.List>
          </Combobox.Popup>
        </Combobox.Positioner>
      </Combobox.Portal>
    </Combobox.Root>
  );
}
