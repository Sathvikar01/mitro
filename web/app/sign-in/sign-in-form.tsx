"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAccount } from "@/lib/account";
import { supabase } from "@/lib/supabase";

const MAIL_ENABLED = process.env.NEXT_PUBLIC_MAIL_ENABLED === "true";

const PROBLEMS: Record<string, string> = {
  invalid_credentials: "The email or the password is not correct.",
  user_already_exists: "This email has an account. Sign in instead.",
  weak_password: "Use a password of 8 characters or more.",
  over_request_rate_limit: "Too many tries. Wait a minute, then try again.",
  email_address_invalid: "Check the email address.",
};

export function SignInForm({ next }: { next: string }) {
  const account = useAccount();
  const router = useRouter();
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    if (account.status === "in") router.replace(next);
  }, [account.status, next, router]);

  async function submit(form: FormData) {
    setBusy(true);
    setProblem(null);
    const credentials = {
      email: String(form.get("email")).trim(),
      password: String(form.get("password")),
    };
    const { error } = creating
      ? await supabase.auth.signUp(credentials)
      : await supabase.auth.signInWithPassword(credentials);
    if (error) {
      setProblem(
        PROBLEMS[error.code ?? ""] ?? "Sign-in did not work. Check your connection and try again.",
      );
      setBusy(false);
    }
  }

  const action = creating ? "Create account" : "Sign in";
  return (
    <>
      <h1 className="font-book text-4xl">{action}</h1>
      {/* "post": a click before the script is ready must not put the password in the address. */}
      <form
        method="post"
        className="mt-8 space-y-5"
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
            required
            className="bg-page h-11 text-base"
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="password">Password</Label>
          <Input
            id="password"
            name="password"
            type="password"
            minLength={8}
            autoComplete={creating ? "new-password" : "current-password"}
            aria-describedby={creating ? "password-help" : undefined}
            required
            className="bg-page h-11 text-base"
          />
          {creating && (
            <p id="password-help" className="text-ink-soft text-[0.9375rem]">
              8 characters or more.
            </p>
          )}
        </div>
        {problem && (
          <p role="alert" className="text-madder">
            {problem}
          </p>
        )}
        <Button type="submit" size="lg" disabled={busy} className="h-11 w-full text-base">
          {busy ? "One moment…" : action}
        </Button>
      </form>
      {!creating && <Forgot />}
      <p className="mt-6">
        {creating ? "You have an account?" : "New to Mitro?"}{" "}
        <button
          type="button"
          className="text-peacock underline underline-offset-4"
          onClick={() => {
            setCreating(!creating);
            setProblem(null);
          }}
        >
          {creating ? "Sign in" : "Create account"}
        </button>
      </p>
      {creating && (
        <p className="text-ink-soft mt-6 text-[0.9375rem] text-pretty">
          Mitro saves your place, highlights, notes and questions, so that you can return to them.
          Your questions and voice recordings go to Sarvam AI to make the answer. We keep the text
          of a voice question, not the recording.
        </p>
      )}
    </>
  );
}

/** A reset link by email, or the plain truth that there is none yet. */
function Forgot() {
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function reset() {
    if (!MAIL_ENABLED) {
      setMessage(
        "Reset by email is not available yet. If you are signed in on another device, you can still read there. To change a password, you need the current one.",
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
    <div className="mt-6">
      <button
        type="button"
        disabled={busy}
        className="text-peacock underline underline-offset-4"
        onClick={reset}
      >
        Forgot password?
      </button>
      <p role="status" className="text-ink-soft mt-2 text-[0.9375rem] text-pretty">
        {message}
      </p>
    </div>
  );
}
