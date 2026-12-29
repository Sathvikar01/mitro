import type { Metadata, Viewport } from "next";
import {
  Anek_Bangla,
  Anek_Devanagari,
  Anek_Gujarati,
  Anek_Gurmukhi,
  Anek_Kannada,
  Anek_Malayalam,
  Anek_Odia,
  Anek_Tamil,
  Anek_Telugu,
  Eczar,
  Mukta,
  Newsreader,
  Noto_Serif_Gujarati,
  Noto_Serif_Malayalam,
  Noto_Serif_Oriya,
  Tiro_Bangla,
  Tiro_Devanagari_Hindi,
  Tiro_Gurmukhi,
  Tiro_Kannada,
  Tiro_Tamil,
  Tiro_Telugu,
} from "next/font/google";

import { Providers } from "@/components/providers";

import "./globals.css";

// Eczar gives the titles their voice, Mukta carries the controls and the text of Mitro, and a book
// speaks in Newsreader. The ten Indian scripts are in Anek, from the makers of Mukta.
const title = Eczar({ variable: "--font-title", subsets: ["latin"] });
const ui = Mukta({
  variable: "--font-ui",
  weight: ["400", "500", "600", "700"],
  subsets: ["latin"],
});
const serif = Newsreader({
  variable: "--font-serif",
  subsets: ["latin"],
  style: ["normal", "italic"],
  axes: ["opsz"],
});
// A font of an Indian script loads only when a page has a letter of it. Tiro has no Malayalam,
// Gujarati and Odia, so there the book text is in Noto Serif.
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

const uiTelugu = Anek_Telugu({
  variable: "--font-ui-telugu",
  subsets: ["telugu"],
  preload: false,
});
const uiTamil = Anek_Tamil({
  variable: "--font-ui-tamil",
  subsets: ["tamil"],
  preload: false,
});
const uiMalayalam = Anek_Malayalam({
  variable: "--font-ui-malayalam",
  subsets: ["malayalam"],
  preload: false,
});
const uiBengali = Anek_Bangla({
  variable: "--font-ui-bengali",
  subsets: ["bengali"],
  preload: false,
});
const uiGujarati = Anek_Gujarati({
  variable: "--font-ui-gujarati",
  subsets: ["gujarati"],
  preload: false,
});
const uiGurmukhi = Anek_Gurmukhi({
  variable: "--font-ui-gurmukhi",
  subsets: ["gurmukhi"],
  preload: false,
});
const uiOdia = Anek_Odia({
  variable: "--font-ui-odia",
  subsets: ["oriya"],
  preload: false,
});
const serifTelugu = Tiro_Telugu({
  variable: "--font-serif-telugu",
  weight: "400",
  subsets: ["telugu"],
  preload: false,
});
const serifTamil = Tiro_Tamil({
  variable: "--font-serif-tamil",
  weight: "400",
  subsets: ["tamil"],
  preload: false,
});
const serifMalayalam = Noto_Serif_Malayalam({
  variable: "--font-serif-malayalam",
  subsets: ["malayalam"],
  preload: false,
});
const serifBengali = Tiro_Bangla({
  variable: "--font-serif-bengali",
  weight: "400",
  subsets: ["bengali"],
  preload: false,
});
const serifGujarati = Noto_Serif_Gujarati({
  variable: "--font-serif-gujarati",
  subsets: ["gujarati"],
  preload: false,
});
const serifGurmukhi = Tiro_Gurmukhi({
  variable: "--font-serif-gurmukhi",
  weight: "400",
  subsets: ["gurmukhi"],
  preload: false,
});
const serifOdia = Noto_Serif_Oriya({
  variable: "--font-serif-odia",
  subsets: ["oriya"],
  preload: false,
});

const ABOUT =
  "Read a book in English and ask about it in English or ten Indian languages. Answers are grounded in your reading progress, with safeguards designed to reduce spoilers.";

export const metadata: Metadata = {
  metadataBase: new URL("https://mitro-reads.vercel.app"),
  title: { default: "Mitro", template: "%s | Mitro" },
  description: ABOUT,
  // The picture is app/opengraph-image.png.
  openGraph: { siteName: "Mitro", type: "website", locale: "en_IN", description: ABOUT },
  twitter: { card: "summary_large_image" },
};

export const viewport: Viewport = {
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f5f8f8" },
    { media: "(prefers-color-scheme: dark)", color: "#0f1b1b" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const fonts = [
    title,
    ui,
    serif,
    uiKannada,
    uiDevanagari,
    uiTelugu,
    uiTamil,
    uiMalayalam,
    uiBengali,
    uiGujarati,
    uiGurmukhi,
    uiOdia,
    serifKannada,
    serifDevanagari,
    serifTelugu,
    serifTamil,
    serifMalayalam,
    serifBengali,
    serifGujarati,
    serifGurmukhi,
    serifOdia,
  ];
  return (
    <html lang="en" suppressHydrationWarning className={fonts.map((f) => f.variable).join(" ")}>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
