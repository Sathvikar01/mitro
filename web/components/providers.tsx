"use client";

import { ThemeProvider } from "next-themes";
import { SWRConfig } from "swr";

import { Toaster } from "@/components/ui/sonner";
import { ApiError, get } from "@/lib/api";

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
      <SWRConfig
        value={{
          fetcher: get,
          revalidateOnFocus: false,
          shouldRetryOnError: (error) => !(error instanceof ApiError) || error.status >= 500,
          errorRetryCount: 2,
        }}
      >
        {children}
        <Toaster position="top-center" />
      </SWRConfig>
    </ThemeProvider>
  );
}
