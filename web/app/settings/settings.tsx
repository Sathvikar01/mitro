"use client";

import { type ReactNode, useEffect, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";

import { LanguageChoice } from "@/components/language-choice";
import { Loading, Problem } from "@/components/loading";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAccount } from "@/lib/account";
import { messageOf, send } from "@/lib/api";
import { useStored } from "@/lib/stored";
import { isRecovering, readerId, supabase } from "@/lib/supabase";
import { isTelegramLink, sameZone, timezones } from "@/lib/today";
import type { CompanionSettings } from "@/lib/types";

const MINUTES = [5, 10, 15, 20, 30, 45, 60];
/** The zone of a reader who never chose one. The server does not tell the two apart. */
const SERVER_ZONE = "Asia/Kolkata";
const FIELD =
  "bg-page border-input focus-visible:border-ring focus-visible:ring-ring/50 h-11 w-full max-w-xs rounded-lg border px-3 text-base outline-none focus-visible:ring-3";

export function Settings() {
  return (
    <>
      <h1 className="font-book text-4xl">Settings</h1>
      <Part title="Language">
        <LanguageChoice legend="Serene answers and briefs you in" />
      </Part>
      <Companion />
      <Part title="Password">
        <ChangePassword />
      </Part>
      <Part title="This device">
        <div className="flex flex-wrap items-center gap-4">
          <span className="flex items-center gap-2">
            Light or dark <ThemeToggle />
          </span>
          <Button variant="outline" size="lg" onClick={() => supabase.auth.signOut()}>
            Sign out
          </Button>
        </div>
      </Part>
    </>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-rule mt-8 border-t pt-6">
      <h2 className="font-book mb-3 text-2xl">{title}</h2>
      {children}
    </section>
  );
}

function Companion() {
  const { data, error, mutate } = useSWR<CompanionSettings>("/companion/settings", {
    revalidateOnFocus: true, // The reader comes back from Telegram, where they pressed Start.
  });
  const [asked, setAsked] = useStored(`serene:zone-asked:${readerId()}`, 0);
  const device = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const zone = data?.timezone;

  async function save(change: Partial<Omit<CompanionSettings, "telegram">>) {
    if (!data) return;
    try {
      await mutate(send<CompanionSettings>("PATCH", "/companion/settings", { body: change }), {
        optimisticData: { ...data, ...change },
        rollbackOnError: true,
        revalidate: false,
      });
      toast("Saved");
    } catch (problem) {
      toast.error(messageOf(problem));
    }
  }

  // The first time only: a reader who never chose a zone gets the zone of this browser.
  useEffect(() => {
    if (!zone || asked) return;
    setAsked(1);
    if (zone !== SERVER_ZONE || sameZone(zone, device)) return;
    send<CompanionSettings>("PATCH", "/companion/settings", { body: { timezone: device } })
      .then((saved) => mutate(saved, { revalidate: false }))
      .catch(() => undefined); // The button below offers the same change.
  }, [zone, asked, setAsked, device, mutate]);

  if (error && !data) {
    return (
      <Part title="Your day">
        <Problem message={messageOf(error)} onRetry={() => mutate()} />
      </Part>
    );
  }
  if (!data) {
    return (
      <Part title="Your day">
        <Loading label="Opening your settings" />
      </Part>
    );
  }
  return (
    <>
      <Part title="Your day">
        <div className="space-y-5">
          <div className="space-y-2">
            <Label htmlFor="minutes">Time to read each day</Label>
            <select
              id="minutes"
              className={FIELD}
              value={data.daily_minutes}
              onChange={(event) => save({ daily_minutes: Number(event.target.value) })}
            >
              {[...new Set([...MINUTES, data.daily_minutes])]
                .sort((a, b) => a - b)
                .map((minutes) => (
                  <option key={minutes} value={minutes}>
                    {minutes} minutes
                  </option>
                ))}
            </select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="brief-at">Briefing time</Label>
            <Input
              key={data.brief_at}
              id="brief-at"
              type="time"
              required
              defaultValue={data.brief_at}
              aria-describedby="brief-at-help"
              className={FIELD}
              onBlur={(event) => {
                const next = event.target.value;
                if (!next) event.target.value = data.brief_at;
                else if (next !== data.brief_at) void save({ brief_at: next });
              }}
            />
            <p id="brief-at-help" className="text-ink-soft text-[0.9375rem]">
              When Serene sends the briefing as a message. You can also open it in the library.
            </p>
          </div>
          <div className="space-y-2">
            <Label htmlFor="timezone">Time zone</Label>
            <select
              id="timezone"
              className={FIELD}
              value={data.timezone}
              onChange={(event) => save({ timezone: event.target.value })}
            >
              {timezones([data.timezone, device]).map((name) => (
                <option key={name} value={name}>
                  {name.replaceAll("_", " ")}
                </option>
              ))}
            </select>
            {!sameZone(data.timezone, device) && (
              <p>
                <button
                  type="button"
                  className="text-peacock text-left underline underline-offset-4"
                  onClick={() => save({ timezone: device })}
                >
                  Use the zone of this device, {device.replaceAll("_", " ")}
                </button>
              </p>
            )}
          </div>
        </div>
      </Part>
      <Part title="Messages">
        <Messages settings={data} save={save} onChange={() => mutate()} />
      </Part>
    </>
  );
}

function Messages({
  settings,
  save,
  onChange,
}: {
  settings: CompanionSettings;
  save: (change: { push_enabled: boolean }) => Promise<void>;
  onChange: () => Promise<unknown>;
}) {
  const [link, setLink] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { telegram } = settings;

  async function run(work: () => Promise<void>) {
    setBusy(true);
    try {
      await work();
    } catch (problem) {
      toast.error(messageOf(problem));
    }
    setBusy(false);
  }

  const connect = () =>
    run(async () => {
      const { url } = await send<{ url: string }>("POST", "/companion/telegram/link");
      if (!isTelegramLink(url)) throw new Error("The link is not correct. Try again.");
      setLink(url);
    });
  const unlink = () =>
    run(async () => {
      await send("DELETE", "/companion/telegram");
      setLink(null);
      await onChange();
      toast("Telegram is disconnected. Serene sends no more messages.");
    });

  if (!telegram.available && !telegram.linked) {
    return (
      <p className="max-w-[56ch] text-pretty">
        Messages are not set up on this server. Your briefing is in the library each day.
      </p>
    );
  }
  if (telegram.linked) {
    return (
      <div className="space-y-4">
        <label className="flex cursor-pointer items-center gap-3 py-1">
          <input
            type="checkbox"
            className="accent-peacock size-5"
            checked={settings.push_enabled}
            onChange={(event) => save({ push_enabled: event.target.checked })}
          />
          Send me the briefing on Telegram each day
        </label>
        <Button variant="outline" size="lg" disabled={busy} onClick={unlink}>
          Disconnect Telegram
        </Button>
      </div>
    );
  }
  return (
    <div className="max-w-[56ch] space-y-4">
      <p className="text-pretty">
        Serene can send your briefing on Telegram once a day. It writes only after you connect, and
        you can stop it at any time.
      </p>
      {link ? (
        <>
          <a
            href={link}
            target="_blank"
            rel="noreferrer"
            className={buttonVariants({ size: "lg", className: "h-11 px-5 text-base" })}
          >
            Open Telegram
          </a>
          <p role="status" className="text-ink-soft text-[0.9375rem]">
            Press Start in Telegram and send /yes to confirm your account. Then come back here. The
            link is only for you and works for a short time.{" "}
            <button type="button" className="underline underline-offset-4" onClick={connect}>
              Get a new link
            </button>
          </p>
        </>
      ) : (
        <Button size="lg" className="h-11 px-5 text-base" disabled={busy} onClick={connect}>
          Connect Telegram
        </Button>
      )}
    </div>
  );
}

const PASSWORD_PROBLEMS: Record<string, string> = {
  invalid_credentials: "The current password is not correct.",
  same_password: "The new password is the same as the current one.",
  weak_password: "Use a password of 8 characters or more.",
  over_request_rate_limit: "Too many tries. Wait a minute, then try again.",
};

function ChangePassword() {
  const account = useAccount();
  const email = account.status === "in" ? account.email : "";
  const [recovering, setRecovering] = useState(isRecovering);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    const { data } = supabase.auth.onAuthStateChange((event) => {
      if (event === "PASSWORD_RECOVERY") setRecovering(true);
    });
    return () => data.subscription.unsubscribe();
  }, []);

  async function change(form: HTMLFormElement) {
    const values = new FormData(form);
    setBusy(true);
    setProblem(null);
    // An open session is not enough: a person at an unlocked device must not take the account.
    const checked = recovering
      ? { error: null }
      : await supabase.auth.signInWithPassword({
          email,
          password: String(values.get("current")),
        });
    const { error } = checked.error
      ? checked
      : await supabase.auth.updateUser({ password: String(values.get("next")) });
    if (error) {
      setProblem(
        PASSWORD_PROBLEMS[error.code ?? ""] ??
          "The password did not change. Check your connection and try again.",
      );
    } else {
      form.reset();
      setRecovering(false);
      toast("Your password is changed");
    }
    setBusy(false);
  }

  return (
    <form
      className="space-y-5"
      onSubmit={(event) => {
        event.preventDefault();
        void change(event.currentTarget);
      }}
    >
      {/* A password manager needs the account name to save the new password. */}
      <input type="hidden" name="username" autoComplete="username" value={email} readOnly />
      {recovering ? (
        <p>Set a new password for your account.</p>
      ) : (
        <div className="space-y-2">
          <Label htmlFor="current">Current password</Label>
          <Input
            id="current"
            name="current"
            type="password"
            autoComplete="current-password"
            required
            className={FIELD}
          />
        </div>
      )}
      <div className="space-y-2">
        <Label htmlFor="next">New password</Label>
        <Input
          id="next"
          name="next"
          type="password"
          minLength={8}
          autoComplete="new-password"
          aria-describedby="next-help"
          required
          className={FIELD}
        />
        <p id="next-help" className="text-ink-soft text-[0.9375rem]">
          8 characters or more.
        </p>
      </div>
      {problem && (
        <p role="alert" className="text-madder">
          {problem}
        </p>
      )}
      <Button type="submit" variant="outline" size="lg" disabled={busy}>
        {busy ? "One moment…" : "Change password"}
      </Button>
    </form>
  );
}
