/** Two leaves of an open book. Together they are an M. */
export function Logo({
  className = "h-6",
  second = "var(--aqua)",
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

export function Wordmark({ second }: { second?: string }) {
  return (
    <span className="group/brand flex items-center gap-2.5">
      <Logo
        second={second}
        className="h-[1.2rem] transition-transform duration-500 ease-out group-hover/brand:scale-x-[0.72]"
      />
      <span className="font-book text-[1.5rem] leading-none font-medium tracking-[-0.03em]">
        Mitro
      </span>
    </span>
  );
}
