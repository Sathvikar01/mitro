import type { Metadata, Viewport } from "next";
import {
  Anek_Devanagari,
  Anek_Kannada,
  Anek_Latin,
  Tiro_Devanagari_Hindi,
  Tiro_Kannada,
} from "next/font/google";

import { Providers } from "@/components/providers";

import "./globals.css";

const anek = Anek_Latin({ variable: "--font-anek", subsets: ["latin"] });
const anekKannada = Anek_Kannada({
  variable: "--font-anek-kannada",
  subsets: ["kannada"],
  preload: false,
});
const anekDevanagari = Anek_Devanagari({
  variable: "--font-anek-devanagari",
  subsets: ["devanagari"],
  preload: false,
});
const tiro = Tiro_Kannada({
  variable: "--font-tiro",
  weight: "400",
  style: ["normal", "italic"],
  subsets: ["latin"],
});
const tiroDevanagari = Tiro_Devanagari_Hindi({
  variable: "--font-tiro-devanagari",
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
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#e6eeec" },
    { media: "(prefers-color-scheme: dark)", color: "#142226" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const fonts = [anek, anekKannada, anekDevanagari, tiro, tiroDevanagari];
  return (
    <html lang="en" suppressHydrationWarning className={fonts.map((f) => f.variable).join(" ")}>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
