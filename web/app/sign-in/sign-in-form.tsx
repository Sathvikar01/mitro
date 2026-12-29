"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type ReactNode, useEffect, useState, useSyncExternalStore } from "react";
import { useSWRConfig } from "swr";

import { LoadingIcon } from "@/components/icons";
import { TrySample } from "@/components/start-link";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAccount } from "@/lib/account";
import { keepGuest } from "@/lib/guest";
import { supabase } from "@/lib/supabase";
import { useWords } from "@/lib/words";
import { ENTRY } from "@/lib/words/entry";

const MAIL_ENABLED = process.env.NEXT_PUBLIC_MAIL_ENABLED === "true";
const GOOGLE = process.env.NEXT_PUBLIC_GOOGLE_SIGN_IN === "true";

type Field = "email" | "password";
type Problems = Partial<Record<Field | "form", ReactNode>>;

/** What the sign-in service says, and the field that can mend it. */
const PROBLEMS: Record<string, [Field | "form", string]> = {
  invalid_credentials: ["form", "The email or the password is not correct."],
  weak_password: ["password", "Use a password of 8 characters or more."],
  over_request_rate_limit: ["form", "Too many tries. Wait a minute, then try again."],
  email_address_invalid: ["email", "Check the email address."],
};
const UNKNOWN = "Sign-in did not work. Check your connection and try again.";

const wrongEmail = (email: string) =>
  !email
    ? "Enter your email address."
    : /^\S+@\S+\.\S+$/.test(email)
      ? undefined
      : "Write the whole address, for example you@example.com.";

const wrongPassword = (password: string, isNew: boolean) =>
  !password
    ? isNew
      ? "Choose a password."
      : "Enter your password."
    : isNew && password.length < 8
      ? "Use 8 characters or more."
      : undefined;

/** Google sends the visitor back to this page, and a failure stands in the address. */
function failedAtGoogle(): string | null {
  const said = new URLSearchParams(`${location.search.slice(1)}&${location.hash.slice(1)}`);
  if (!said.has("error") && !said.has("error_code")) return null;
  return said.get("error_code") === "identity_already_exists"
    ? "This Google account already has a Mitro account. Sign in to it instead."
    : "Google sign-in did not work. Try again, or use your email.";
}
const never = () => () => {};

export function SignInForm({ next, isNew: creating }: { next: string; isNew: boolean }) {
  const account = useAccount();
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const { t, lang } = useWords(ENTRY);
  const [visible, setVisible] = useState(false);
  const [confirmation, setConfirmation] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problems, setProblems] = useState<Problems>({});
  const googleProblem = useSyncExternalStore(never, failedAtGoogle, () => null);

  const guest = account.status === "in" && account.guest;
  // The words of the page do not change while the guest becomes a reader, or a visitor a guest.
  const [upgrading, setUpgrading] = useState(false);
  // Only the sample makes a guest here. The press itself does not show this: React does a press
  // from before the script without onSubmit, and the button must stay until its work ends.
  const [cameAsGuest, setCameAsGuest] = useState<boolean | null>(null);
  if (cameAsGuest === null && account.status !== "loading") setCameAsGuest(guest);
  const trying = guest && cameAsGuest === false;
  const keeping = creating && (upgrading || (guest && !trying));

  // A guest is signed in too, but came here to get an account.
  const done = account.status === "in" && !guest && !busy;
  useEffect(() => {
    if (done) router.replace(next);
  }, [done, next, router]);

  function show(found: Problems) {
    setProblems(found);
    const first = found.email ? "email" : found.password ? "password" : null;
    // The field needs its message before it gets the focus: a screen reader reads both.
    if (first) requestAnimationFrame(() => document.getElementById(first)?.focus());
  }

  /** `waits`: the account is not open before the reader confirms the email. */
  async function enter(credentials: { email: string; password: string }) {
    if (!creating) {
      const { error } = await supabase.auth.signInWithPassword(credentials);
      return { error, waits: false };
    }
    if (!guest) {
      const { data, error } = await supabase.auth.signUp(credentials);
      return { error, waits: !data.session };
    }
    const { data, error } = await keepGuest(credentials);
    // The token from before still says "guest", and the API believes the token.
    if (!error) await supabase.auth.refreshSession();
    return { error, waits: data.user?.is_anonymous ?? false };
  }

  async function submit(form: FormData) {
    const email = String(form.get("email")).trim();
    const password = String(form.get("password"));
    const wrong = { email: wrongEmail(email), password: wrongPassword(password, creating) };
    if (wrong.email || wrong.password) return show(wrong);
    setBusy(true);
    setUpgrading(guest);
    setProblems({});
    const { error, waits } = await enter({ email, password });
    if (!error && !waits) {
      // What this tab knows belongs to the reader from before.
      void mutate(() => true, undefined);
      router.replace(next);
      return;
    }
    setBusy(false);
    setUpgrading(false);
    if (!error) return setConfirmation(true);
    const code = error.code ?? "";
    if (code === "email_exists" || code === "user_already_exists") return show({ email: taken });
    const [field, text] = PROBLEMS[code] ?? ["form", UNKNOWN];
    show({ [field]: text });
  }

  const signIn = (
    <Link href={{ pathname: "/sign-in", query: { next } }} replace className="link font-medium">
      Sign in
    </Link>
  );
  const taken = guest ? (
    <>
      This email already has an account. {signIn} to it, or use another email here. The books and
      notes of this visit can only stay in a new account.
    </>
  ) : (
    <>This email has an account. {signIn} instead.</>
  );

  async function withGoogle() {
    setBusy(true);
    setProblems({});
    const query = new URLSearchParams({ ...(creating && { new: "1" }), next });
    const request = {
      provider: "google" as const,
      options: { redirectTo: `${location.origin}/sign-in?${query}` },
    };
    const { error } = await (creating && guest
      ? supabase.auth.linkIdentity(request)
      : supabase.auth.signInWithOAuth(request));
    if (!error) return; // The browser is on its way to Google.
    setBusy(false);
    show({ form: "Google sign-in did not work. Try again, or use your email." });
  }

  /** The email for a new password, or null when the field needs the reader first. */
  function askForEmail() {
    const field = document.getElementById("email") as HTMLInputElement;
    const email = field.value.trim();
    const wrong = wrongEmail(email);
    if (wrong) show({ email: wrong });
    return wrong ? null : email;
  }

  const action = creating ? "Create account" : "Sign in";
  const formProblem = problems.form ?? (busy ? null : googleProblem);
  return (
    <>
      {keeping ? (
        <div lang={lang}>
          <h1 className="display text-title wrap-anywhere">{t.keepTitle}</h1>
          <p className="text-soft mt-3 text-pretty">{t.keepHelp}</p>
        </div>
      ) : (
        <h1 className="display text-[2.5rem] leading-tight">{action}</h1>
      )}
      {guest && !creating && !trying && (
        <p className="bg-wash text-small mt-4 rounded-lg px-4 py-3 text-pretty">
          The books and notes of this visit do not move to another account.{" "}
          <Link
            href={{ pathname: "/sign-in", query: { new: "1", next } }}
            replace
            className="link font-medium"
          >
            Keep them with a new account
          </Link>
          .
        </p>
      )}

      {GOOGLE && (
        <Button
          variant="outline"
          size="lg"
          disabled={busy}
          className="mt-7 w-full"
          onClick={withGoogle}
        >
          Continue with Google
        </Button>
      )}

      {/* React keeps a click that comes before the script is ready, and does the action then. After
          that, onSubmit does the work, because an action empties the fields. The messages stand
          under the fields, so the browser does not show its own. */}
      <form
        noValidate
        action={submit}
        className="mt-7 space-y-5"
        onChange={() => {
          setProblems({});
          setConfirmation(false);
        }}
        onSubmit={(event) => {
          event.preventDefault();
          void submit(new FormData(event.currentTarget));
        }}
      >
        <div className="space-y-2">
          <Label htmlFor="email">Email</Label>
          <Input
            id="email"
            name="email"
            type="email"
            autoComplete="email"
            placeholder="you@example.com"
            autoCapitalize="none"
            spellCheck={false}
            required
            aria-invalid={Boolean(problems.email)}
            aria-describedby={problems.email ? "email-problem" : undefined}
            className="aria-invalid:border-brick"
          />
          {problems.email && (
            <p id="email-problem" className="text-brick text-small text-pretty">
              {problems.email}
            </p>
          )}
        </div>
        <div className="space-y-2">
          <Label htmlFor="password">Password</Label>
          <div className="relative">
            <Input
              id="password"
              name="password"
              type={visible ? "text" : "password"}
              autoComplete={creating ? "new-password" : "current-password"}
              aria-invalid={Boolean(problems.password)}
              aria-describedby={
                problems.password ? "password-problem" : creating ? "password-help" : undefined
              }
              className="aria-invalid:border-brick pr-18"
              spellCheck={false}
              autoCapitalize="none"
              required
            />
            <button
              type="button"
              aria-controls="password"
              onClick={() => setVisible(!visible)}
              className="text-voice absolute inset-y-0.5 right-1 min-w-15 rounded-md px-2 text-sm font-medium hover:underline"
            >
              {visible ? "Hide" : "Show"}
              <span className="sr-only"> password</span>
            </button>
          </div>
          {problems.password ? (
            <p id="password-problem" className="text-brick text-small">
              {problems.password}
            </p>
          ) : (
            creating && (
              <p id="password-help" className="text-soft text-small">
                8 characters or more.
              </p>
            )
          )}
        </div>
        {formProblem && (
          <p role="alert" className="text-brick bg-brick/5 text-small rounded-lg px-3 py-2">
            {formProblem}
          </p>
        )}
        {confirmation && (
          <p role="status" className="text-voice bg-wash rounded-lg p-3">
            Check your email for a confirmation link before signing in.
          </p>
        )}
        <Button type="submit" size="lg" disabled={busy || confirmation} className="w-full">
          {busy && <LoadingIcon />}
          {busy ? (creating ? "Creating account…" : "Signing in…") : action}
        </Button>
      </form>
      {!creating && <Forgot askForEmail={askForEmail} />}
      <div className="text-small mt-4 flex flex-wrap items-center justify-center gap-x-2">
        <p className="text-soft">{creating ? "Already have an account?" : "New to Mitro?"}</p>
        <Link
          href={{ pathname: "/sign-in", query: creating ? { next } : { new: "1", next } }}
          replace
          className="link inline-flex min-h-11 items-center font-medium"
        >
          {creating ? "Sign in" : "Create account"}
        </Link>
      </div>
      {(!guest || trying) && (
        <div className="border-rule mt-4 border-t pt-6">
          <TrySample className="w-full" />
          <p className="text-soft text-small mt-2 text-center text-pretty">
            See Mitro with a sample history. No account needed.
          </p>
        </div>
      )}
      {creating && (
        <p className="text-soft mt-6 text-sm leading-relaxed text-pretty">
          Mitro saves your progress, notes, highlights and questions. Sarvam AI processes questions
          and audio. Read more in{" "}
          <Link href="/privacy" className="link">
            Privacy
          </Link>
          .
        </p>
      )}
    </>
  );
}

/** A reset link by email, or the plain truth that there is none yet. */
function Forgot({ askForEmail }: { askForEmail: () => string | null }) {
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function reset() {
    if (!MAIL_ENABLED) {
      setMessage(
        "Email reset is unavailable. If you’re signed in on another device, change your password in Settings using your current password.",
      );
      return;
    }
    const email = askForEmail();
    if (!email) return;
    setBusy(true);
    const { error } = await supabase.auth.resetPasswordForEmail(email, {
      redirectTo: `${location.origin}/settings`,
    });
    setMessage(
      error
        ? (PROBLEMS[error.code ?? ""]?.[1] ?? "The email was not sent. Try again.")
        : "If this email has an account, a link to set a new password is on its way.",
    );
    setBusy(false);
  }

  return (
    <div className="mt-1">
      <Button
        type="button"
        variant="ghost"
        disabled={busy}
        className="mx-auto flex text-sm"
        onClick={reset}
      >
        {busy ? "Sending link…" : "Forgot password?"}
      </Button>
      <p role="status" className="text-soft text-small text-pretty">
        {message}
      </p>
    </div>
  );
}
