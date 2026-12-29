/** Two leaves of an open book. Together they are an M. The same picture is in app/icon.svg. */
export function Logo({ className = "h-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden className={`w-auto shrink-0 ${className}`}>
      <rect width="32" height="32" rx="7" fill="#85ced1" />
      <path className="leaf" fill="#163d3e" d="M5.5 6.5 15 13v13.5L5.5 20z" />
      <path className="leaf" fill="#f5f8f8" d="M26.5 6.5 17 13v13.5l9.5-6.5z" />
    </svg>
  );
}

export function Wordmark() {
  return (
    <span className="group/brand flex min-h-11 items-center gap-2.5">
      <Logo className="h-9 transition-transform duration-500 ease-out group-hover/brand:-rotate-6" />
      <span className="display text-[1.7rem] leading-none">Mitro</span>
    </span>
  );
}
