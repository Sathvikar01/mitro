import { Button } from "@/components/ui/button";

/** A drop on still water, and what is on its way. */
export function Loading({ label }: { label: string }) {
  return (
    <div
      role="status"
      className="text-soft flex flex-col items-center gap-6 px-6 py-28 text-center"
    >
      <svg viewBox="0 0 120 40" aria-hidden className="text-voice w-30 fill-none stroke-current">
        {[0, 1, 2].map((ring) => (
          <ellipse
            key={ring}
            cx="60"
            cy="20"
            rx="54"
            ry="17"
            className="ripple"
            style={{ animationDelay: `${ring * -0.8}s` }}
          />
        ))}
      </svg>
      <p>{label}…</p>
    </div>
  );
}

export function Problem({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="mx-auto max-w-xl px-6 py-28 text-center">
      <p className="display text-title">{message}</p>
      {onRetry && (
        <Button variant="outline" className="mt-6" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}
