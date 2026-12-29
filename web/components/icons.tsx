import type { ReactNode, SVGProps } from "react";

// One hand, one pen: 24 units, a 1.6 line, round ends.
const icon = (drawing: ReactNode) =>
  function Icon({ className = "", ...rest }: SVGProps<SVGSVGElement>) {
    return (
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.6}
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden
        className={`size-5 shrink-0 ${className}`}
        {...rest}
      >
        {drawing}
      </svg>
    );
  };

export const BackIcon = icon(<path d="M20 12H4.5M11 5l-7 7 7 7" />);
export const DownIcon = icon(<path d="m6 9.5 6 6 6-6" />);
export const CloseIcon = icon(<path d="m6 6 12 12M18 6 6 18" />);
export const PlusIcon = icon(<path d="M12 5v14M5 12h14" />);
export const MinusIcon = icon(<path d="M5 12h14" />);
export const CheckIcon = icon(<path d="m5 12.5 4.5 4.5L19 7.5" />);
export const PlayIcon = icon(<path d="M8 5.2v13.6L18.8 12z" fill="currentColor" />);
export const PauseIcon = icon(<path d="M8.5 6v12M15.5 6v12" strokeWidth={3} />);
export const MicIcon = icon(
  <path d="M12 3.5a3 3 0 0 0-3 3V11a3 3 0 0 0 6 0V6.5a3 3 0 0 0-3-3ZM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" />,
);
export const TrashIcon = icon(
  <path d="M4.5 6.5h15M9.5 6.5V4h5v2.5M6.5 6.5l1 13.5h9l1-13.5M10.5 10.5V16M13.5 10.5V16" />,
);
export const HighlightIcon = icon(
  <path d="M4 20.5h16M8.5 16.5 6 14l8.5-9.5L19 9l-8.5 8zM6 14l-1.5 3h4" />,
);
export const NoteIcon = icon(
  <path d="M5 4.5h14V14l-5.5 5.5H5zM19 14h-5.5v5.5M8.5 9h7M8.5 12.5h3" />,
);
export const ExplainIcon = icon(
  <path d="M4 5.5c3-.8 5.8-.3 8 1.5 2.2-1.8 5-2.3 8-1.5V18c-3-.8-5.8-.3-8 1.5-2.2-1.8-5-2.3-8-1.5zM12 7v12.5" />,
);
export const TranslateIcon = icon(
  <path d="M3.5 6h9M8 3.5V6M11 6c-.8 3.5-3.2 6-7 7.5M6 9c1 2 2.8 3.5 5 4.5M12 20.5l4-10 4 10M13.3 17.5h5.4" />,
);
export const AskIcon = icon(<path d="M4 5h16v11.5h-8.5L7 20.5v-4H4zM8 9.5h8M8 12.5h5" />);
export const TypeIcon = icon(
  <path d="m3 18.5 5-13 5 13M4.7 14.5h6.6M21 12.5v6M21 15.5a2.7 3 0 1 1-5.4 0 2.7 3 0 0 1 5.4 0Z" />,
);
export const FocusIcon = icon(
  <path d="M4 9V4.5h4.5M15.5 4.5H20V9M20 15v4.5h-4.5M8.5 19.5H4V15M9 10h6M9 14h4" />,
);
export const UploadIcon = icon(<path d="M12 15.5V4M7 8.5 12 4l5 4.5M4.5 14v6h15v-6" />);
export const SettingsIcon = icon(
  <path d="M4 7h9M18 7h2M4 17h2M11 17h9M15.5 9.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5ZM8.5 19.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Z" />,
);
export const TodayIcon = icon(
  <path d="M3 18.5c1.5 0 1.5 1 3 1s1.5-1 3-1 1.5 1 3 1 1.5-1 3-1 1.5 1 3 1 1.5-1 3-1M6 14.5a6 6 0 0 1 12 0M12 5V3M5 7.5 3.7 6.2M19 7.5l1.3-1.3" />,
);
export const LibraryIcon = icon(
  <path d="M4.5 4.5h4v15h-4zM8.5 7h4v12.5h-4zM14 6.7l3.7-1 3.6 13-3.7 1z" />,
);
export const JournalIcon = icon(
  <path d="M6 3.5h13v17H6A1.5 1.5 0 0 1 4.5 19V5A1.5 1.5 0 0 1 6 3.5ZM9 3.5v17M12.5 8.5H16M12.5 12H16" />,
);
export const HistoryIcon = icon(<path d="M4 15.5A8.5 8.5 0 1 0 4.3 8M4 3.5V8h4.5M12 8v4.7l3 2" />);
export const LoadingIcon = icon(
  <path d="M12 3.5a8.5 8.5 0 1 1-8.5 8.5" className="origin-center animate-spin" />,
);
export const MoreIcon = icon(<path d="M5.5 12h.01M12 12h.01M18.5 12h.01" strokeWidth={2.8} />);
export const FlameIcon = icon(
  <path d="M12 21c-3.9 0-6.5-2.6-6.5-6.2 0-3.4 2.4-5.2 3.6-8.3.5 1.7 1.4 2.8 2.6 3.4.3-2.9 1.7-5.3 4-6.9-.3 3 .9 4.9 2.1 6.6.9 1.3 1.7 2.9 1.7 5.1C19.5 18.4 16 21 12 21zM12 21c-1.7 0-2.9-1.2-2.9-2.9 0-1.6 1.2-2.5 2.2-3.8.5 1 1.2 1.5 1.9 1.7.1-.9.5-1.6 1-2.1.6 1 1.6 2 1.6 3.9 0 1.9-1.6 3.2-3.8 3.2z" />,
);
export const FreezeIcon = icon(
  <path d="M12 3v18M4.2 7.5l15.6 9M4.2 16.5l15.6-9M9.5 4.5 12 7l2.5-2.5M9.5 19.5 12 17l2.5 2.5" />,
);
