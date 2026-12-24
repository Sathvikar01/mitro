export function Loading({ label }: { label: string }) {
  return (
    <p role="status" className="text-ink-soft mx-auto max-w-xl px-6 py-24 text-center">
      {label}…
    </p>
  );
}

export function Problem({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="mx-auto max-w-xl px-6 py-24 text-center">
      <p>{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="text-peacock mt-3 underline underline-offset-4"
        >
          Try again
        </button>
      )}
    </div>
  );
}
