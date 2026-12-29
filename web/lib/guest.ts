import { supabase } from "./supabase";

/**
 * Opens a private account without an email, so a visitor can read and ask at once. It becomes a
 * full account when the reader adds an email and a password, and keeps everything.
 * False: this project does not allow guests, or the network failed. Then the sign-up page helps.
 */
export async function startAsGuest(): Promise<boolean> {
  const { data } = await supabase.auth.getSession();
  if (data.session) return true;
  const { error } = await supabase.auth.signInAnonymously();
  return !error;
}

/** Turns the guest into a reader with an email and a password. The books and notes stay. */
export const keepGuest = (credentials: { email: string; password: string }) =>
  supabase.auth.updateUser(credentials);
