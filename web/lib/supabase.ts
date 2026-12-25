import { createClient } from "@supabase/supabase-js";

export const supabase = createClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL!,
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!,
);

// The last known token. A page that closes cannot wait for an async session lookup.
let token: string | null = null;
let reader: string | null = null;
// The reader came from a reset link, so they cannot give the old password.
let recovering = false;
supabase.auth.onAuthStateChange((event, session) => {
  if (event === "PASSWORD_RECOVERY") recovering = true;
  if (event === "SIGNED_OUT" || event === "USER_UPDATED") recovering = false;
  token = session?.access_token ?? null;
  reader = session?.user.id ?? null;
});

export const lastToken = () => token;
export const readerId = () => reader;
export const isRecovering = () => recovering;

export async function freshToken(): Promise<string | null> {
  const { data } = await supabase.auth.getSession();
  token = data.session?.access_token ?? null;
  return token;
}
