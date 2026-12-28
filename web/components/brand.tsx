/** Two leaves of an open book. Together they are an M. */
export function Logo({
  className = "h-6",
  second = "var(--aqua-line)",
}: {
  className?: string;
  second?: string;
}) {
  return (
    <svg viewBox="0 0 21 20" aria-hidden className={`w-auto ${className}`}>
      <path d="M0 0 9.5 6.5V20L0 13.5z" fill="currentColor" />
      <path d="M21 0 11.5 6.5V20l9.5-6.5z" fill={second} />
    </svg>
  );
}

/** On the water the second leaf is a lighter ink: aqua would go away there. */
export function Wordmark({ water = false }: { water?: boolean }) {
  return (
    <span className="group/brand flex min-h-11 items-center gap-2.5">
      <Logo
        second={water ? "color-mix(in srgb, currentColor 62%, transparent)" : undefined}
        className="h-[1.48rem] transition-transform duration-500 ease-out group-hover/brand:scale-x-[0.72]"
      />
      <span className="display text-[1.7rem] leading-none">Mitro</span>
    </span>
  );
}
