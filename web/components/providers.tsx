"use client";

import { ThemeProvider } from "next-themes";
import { SWRConfig } from "swr";

import { StillWater } from "@/components/moving-water";
import { Toaster } from "@/components/ui/sonner";
import { ApiError, get } from "@/lib/api";

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider
      attribute="class"
      themes={["light", "sepia", "dark"]}
      value={{ light: "light", sepia: "sepia-paper", dark: "dark" }}
      defaultTheme="system"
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
        {children}
        <Toaster />
        <StillWater />
      </SWRConfig>
    </ThemeProvider>
  );
}
