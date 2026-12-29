"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { LoadingIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAccount } from "@/lib/account";
import { DEMO } from "@/lib/demo";
import { supabase } from "@/lib/supabase";

const MAIL_ENABLED = process.env.NEXT_PUBLIC_MAIL_ENABLED === "true";

const PROBLEMS: Record<string, string> = {
  invalid_credentials: "The email or the password is not correct.",
  user_already_exists: "This email has an account. Sign in instead.",
  weak_password: "Use a password of 8 characters or more.",
  over_request_rate_limit: "Too many tries. Wait a minute, then try again.",
  email_address_invalid: "Check the email address.",
};

export function SignInForm({ next, isNew: creating }: { next: string; isNew: boolean }) {
  const account = useAccount();
  const router = useRouter();
  const [visible, setVisible] = useState(false);
  const [confirmation, setConfirmation] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    if (account.status === "in") router.replace(next);
  }, [account.status, next, router]);

  async function submit(credentials: { email: string; password: string }, isNew = creating) {
    setBusy(true);
    setProblem(null);
    const { data, error } = isNew
      ? await supabase.auth.signUp(credentials)
      : await supabase.auth.signInWithPassword(credentials);
    if (error) {
      setProblem(
        PROBLEMS[error.code ?? ""] ?? "Sign-in did not work. Check your connection and try again.",
      );
      setBusy(false);
    } else if (isNew && !data.session) {
      setConfirmation(true);
      setBusy(false);
    }
  }

  const submitForm = (form: FormData) =>
    void submit({
      email: String(form.get("email")).trim(),
      password: String(form.get("password")),
    });

  const action = creating ? "Create account" : "Sign in";
  const demo = DEMO.email && DEMO.password;
  return (
    <>
      <h1 className="display text-[2.5rem] leading-tight">{action}</h1>
      {demo && <Demo busy={busy} second={creating} onOpen={() => void submit(DEMO, false)} />}

      {/* React keeps a click that comes before the script is ready, and does the action then. After
          that, onSubmit does the work, because an action empties the fields. */}
      <form
        action={submitForm}
        className="mt-7 space-y-5"
        onChange={() => {
          setProblem(null);
          setConfirmation(false);
        }}
        onSubmit={(event) => {
          event.preventDefault();
          submitForm(new FormData(event.currentTarget));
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
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="password">Password</Label>
          <div className="relative">
            <Input
              id="password"
              name="password"
              type={visible ? "text" : "password"}
              minLength={8}
              autoComplete={creating ? "new-password" : "current-password"}
              aria-describedby={creating ? "password-help" : undefined}
              className="pr-18"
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
          {creating && (
            <p id="password-help" className="text-soft text-small">
              8 characters or more.
            </p>
          )}
        </div>
        {problem && (
          <p role="alert" className="text-brick bg-brick/5 text-small rounded-lg px-3 py-2">
            {problem}
          </p>
        )}
        {confirmation && (
          <p role="status" className="text-voice bg-wash rounded-lg p-3">
            Check your email for a confirmation link before signing in.
          </p>
        )}
        <Button
          type="submit"
          size="lg"
          variant={demo && !creating ? "outline" : "default"}
          disabled={busy || confirmation}
          className="w-full"
        >
          {busy && <LoadingIcon />}
          {busy ? (creating ? "Creating account…" : "Signing in…") : action}
        </Button>
      </form>
      {!creating && <Forgot />}
      <div className="border-rule text-small mt-5 flex flex-wrap items-center justify-center gap-x-2 border-t pt-3">
        <p className="text-soft">{creating ? "Already have an account?" : "New to Mitro?"}</p>
        <Link
          href={{ pathname: "/sign-in", query: creating ? { next } : { new: "1", next } }}
          replace
          className="link inline-flex min-h-11 items-center font-medium"
        >
          {creating ? "Sign in" : "Create account"}
        </Link>
      </div>
      {creating && (
        <p className="text-soft mt-3 text-sm leading-relaxed text-pretty">
          Mitro saves your progress, notes, highlights and questions. Sarvam AI processes questions
          and audio. Mitro keeps transcripts only for voice questions.
        </p>
      )}
    </>
  );
}

/** The credentials stand in plain sight, for a visitor who wants to type them on another device. */
function Demo({
  busy,
  second,
  onOpen,
}: {
  busy: boolean;
  /** Another button is the main one of the page. */
  second: boolean;
  onOpen: () => void;
}) {
  return (
    <section aria-labelledby="demo-account" className="bg-wash mt-6 rounded-xl p-4 sm:p-5">
      <h2 id="demo-account" className="text-lead font-medium">
        Demo account
      </h2>
      <p className="text-soft text-small">Opens with sample books, notes and history.</p>
      <dl className="mt-3 grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1">
        <dt className="text-soft">Email</dt>
        <dd className="font-medium break-all select-all">{DEMO.email}</dd>
        <dt className="text-soft">Password</dt>
        <dd className="font-medium break-all select-all">{DEMO.password}</dd>
      </dl>
      <form action={onOpen} className="mt-4">
        <Button
          type="submit"
          size="lg"
          variant={second ? "outline" : "default"}
          disabled={busy}
          className="w-full"
        >
          Try demo
        </Button>
      </form>
    </section>
  );
}

/** A reset link by email, or the plain truth that there is none yet. */
function Forgot() {
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function reset() {
    if (!MAIL_ENABLED) {
      setMessage(
        "Email reset is unavailable. If you’re signed in on another device, change your password in Settings using your current password.",
      );
      return;
    }
    const field = document.getElementById("email") as HTMLInputElement | null;
    if (!field?.reportValidity()) return;
    setBusy(true);
    const { error } = await supabase.auth.resetPasswordForEmail(field.value.trim(), {
      redirectTo: `${location.origin}/settings`,
    });
    setMessage(
      error
        ? (PROBLEMS[error.code ?? ""] ?? "The email was not sent. Try again.")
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
