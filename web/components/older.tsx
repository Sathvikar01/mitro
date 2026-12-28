import { Button } from "@/components/ui/button";
import { messageOf } from "@/lib/api";

export type OlderPart = {
  /** Something older exists, or can exist. */
  any: boolean;
  waiting: boolean;
  error: unknown;
  show: () => void;
};

/** The way to the next page of a long list. Without older entries, nothing is here. */
export function Older({ older, label }: { older: OlderPart; label: string }) {
  if (!older.any) return null;
  return (
    <div className="mt-14">
      <Button variant="outline" disabled={older.waiting} onClick={older.show}>
        {older.waiting ? "Opening…" : label}
      </Button>
      {Boolean(older.error) && !older.waiting && (
        <p role="alert" className="mt-3">
          {messageOf(older.error)}
        </p>
      )}
    </div>
  );
}
