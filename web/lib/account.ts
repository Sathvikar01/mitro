"use client";

import { useSyncExternalStore } from "react";

import { supabase } from "./supabase";

export type Account =
  { status: "loading" | "out" } | { status: "in"; email: string; guest: boolean };

const LOADING: Account = { status: "loading" };
let account: Account = LOADING;
const listeners = new Set<() => void>();

// One subscription for the whole app: every component must hear about the same change.
if (typeof window !== "undefined") {
  supabase.auth.onAuthStateChange((_event, session) => {
    const email = session?.user.email ?? "";
    const status = session ? "in" : "out";
    const guest = session?.user.is_anonymous ?? false;
    const same = account.status !== "in" || (account.email === email && account.guest === guest);
    if (account.status === status && same) return;
    account = session ? { status: "in", email, guest } : { status: "out" };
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
