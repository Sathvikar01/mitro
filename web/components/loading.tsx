"use client";

import { useHoldsScreen } from "@/components/loading-screen";
import { Button } from "@/components/ui/button";
import { SPREAD } from "@/lib/column";

const Bar = ({ className = "" }: { className?: string }) => (
  <span className={`bg-rule block h-4 rounded-sm ${className}`} />
);

/** The form of what comes, so that the page does not jump when it is here. */
const FORMS = {
  lines: (
    <div className="max-w-[40rem] space-y-3">
      <Bar />
      <Bar className="w-11/12" />
      <Bar className="w-3/5" />
    </div>
  ),
  list: (
    <div className="space-y-14">
      {[0, 1, 2].map((row) => (
        <div key={row} className={`${SPREAD} gap-y-3`}>
          <div className="space-y-3">
            <Bar />
            <Bar className="w-3/4" />
          </div>
          <Bar className="w-32" />
        </div>
      ))}
    </div>
  ),
  shelf: (
    <div className="grid grid-cols-2 gap-x-6 gap-y-14 sm:grid-cols-3 sm:gap-x-10 lg:grid-cols-4 lg:gap-x-14">
      {[0, 1].map((book) => (
        <span key={book} className="bg-rule block aspect-[2/3] rounded-md" />
      ))}
    </div>
  ),
  page: (
    <div className="space-y-4">
      <Bar className="mb-10 h-9 w-3/5" />
      {[0, 1, 2, 3, 4, 5, 6].map((line) => (
        <Bar key={line} />
      ))}
      <Bar className="w-2/5" />
    </div>
  ),
};

/** The first load of a page is behind the loading screen. Later loads show the form of what comes. */
export function Loading({ label, form = "lines" }: { label: string; form?: keyof typeof FORMS }) {
  const covered = useHoldsScreen();
  if (covered) return null;
  return (
    <div role="status">
      <p className="text-soft">{label}…</p>
      <div aria-hidden className="coming mt-8">
        {FORMS[form]}
      </div>
    </div>
  );
}

export function Problem({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="max-w-[40rem]">
      <p className="text-lead text-pretty">{message}</p>
      {onRetry && (
        <Button variant="outline" className="mt-5" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}
