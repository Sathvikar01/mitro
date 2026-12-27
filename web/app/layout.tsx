import type { Metadata, Viewport } from "next";
import {
  Anek_Devanagari,
  Anek_Kannada,
  Geist,
  Newsreader,
  Tiro_Devanagari_Hindi,
  Tiro_Kannada,
} from "next/font/google";

import { Providers } from "@/components/providers";

import "./globals.css";

const ui = Geist({ variable: "--font-ui", subsets: ["latin"] });
const serif = Newsreader({
  variable: "--font-serif",
  subsets: ["latin"],
  style: ["normal", "italic"],
  axes: ["opsz"],
});
// Kannada and Devanagari load only when a page has a letter of them.
const uiKannada = Anek_Kannada({
  variable: "--font-ui-kannada",
  subsets: ["kannada"],
  preload: false,
});
const uiDevanagari = Anek_Devanagari({
  variable: "--font-ui-devanagari",
  subsets: ["devanagari"],
  preload: false,
});
const serifKannada = Tiro_Kannada({
  variable: "--font-serif-kannada",
  weight: "400",
  subsets: ["kannada"],
  preload: false,
});
const serifDevanagari = Tiro_Devanagari_Hindi({
  variable: "--font-serif-devanagari",
  weight: "400",
  subsets: ["devanagari"],
  preload: false,
});

export const metadata: Metadata = {
  title: { default: "Mitro", template: "%s | Mitro" },
  description:
    "Read a book in English and ask about it in Kannada, Hindi or English. Answers are grounded in your reading progress, with safeguards designed to reduce spoilers.",
};

export const viewport: Viewport = {
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f7f8f5" },
    { media: "(prefers-color-scheme: dark)", color: "#0f1b1b" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const fonts = [ui, serif, uiKannada, uiDevanagari, serifKannada, serifDevanagari];
  return (
    <html lang="en" suppressHydrationWarning className={fonts.map((f) => f.variable).join(" ")}>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
