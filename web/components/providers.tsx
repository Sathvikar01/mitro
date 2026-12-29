"use client";

import { ThemeProvider, useTheme } from "next-themes";
import { usePathname } from "next/navigation";
import { useEffect } from "react";
import { SWRConfig } from "swr";

import { StillWater } from "@/components/moving-water";
import { TabBar } from "@/components/tab-bar";
import { Toaster } from "@/components/ui/sonner";
import { ApiError, get } from "@/lib/api";

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider
      attribute="class"
      themes={["light", "sepia", "dark"]}
      value={{ light: "light", sepia: "sepia-paper", dark: "dark" }}
      defaultTheme="light" // A reader can choose the light of the device in the settings.
      enableSystem
      disableTransitionOnChange
    >
      <SWRConfig
        value={{
          fetcher: get,
          revalidateOnFocus: false,
          shouldRetryOnError: (error) => !(error instanceof ApiError) || error.status >= 500,
          errorRetryCount: 2,
        }}
      >
        <BarColour />
        <TabBar />
        {children}
        <Toaster />
        <StillWater />
      </SWRConfig>
    </ThemeProvider>
  );
}

/** The same colours as `--paper` in globals.css. */
const PAPER: Record<string, string> = { light: "#f5f8f8", sepia: "#efe6d4", dark: "#0f1b1b" };

/** The bar of the browser has the colour of the page, also in a light that the reader chose. */
function BarColour() {
  const { resolvedTheme } = useTheme();
  const path = usePathname();
  useEffect(() => {
    const colour = PAPER[resolvedTheme ?? "light"];
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", colour);
  }, [resolvedTheme, path]);
  return null;
}
