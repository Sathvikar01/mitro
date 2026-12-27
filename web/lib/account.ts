"use client";

import { useSyncExternalStore } from "react";

import { forgetSpeech } from "./speech";
import { supabase } from "./supabase";

export type Account = { status: "loading" | "out" } | { status: "in"; email: string };

const LOADING: Account = { status: "loading" };
let account: Account = LOADING;
const listeners = new Set<() => void>();

// One subscription for the whole app: every component must hear about the same change.
if (typeof window !== "undefined") {
  supabase.auth.onAuthStateChange((_event, session) => {
    if (!session) forgetSpeech();
    const email = session?.user.email ?? "";
    const status = session ? "in" : "out";
    if (account.status === status && (account.status !== "in" || account.email === email)) return;
    account = session ? { status: "in", email } : { status: "out" };
    listeners.forEach((notify) => notify());
  });
}

function subscribe(notify: () => void) {
  listeners.add(notify);
  return () => {
    listeners.delete(notify);
  };
}

export const useAccount = () =>
  useSyncExternalStore(
    subscribe,
    () => account,
    () => LOADING,
  );
