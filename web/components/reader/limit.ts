import { ApiError } from "@/lib/api";

/** A guest reached a limit. Only an account helps, so a second try is useless. */
export const needsAccount = (error: unknown) =>
  error instanceof ApiError && (error.code === "guest_limit" || error.code === "account_needed");

/** The way to an account and back to this page. */
export const accountPath = (here: string) => `/sign-in?new=1&next=${encodeURIComponent(here)}`;
