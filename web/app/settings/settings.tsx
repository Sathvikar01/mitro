"use client";

import { type ReactNode, useEffect, useState } from "react";
import { toast } from "sonner";
import useSWR, { useSWRConfig } from "swr";

import { LanguageChoice } from "@/components/language-choice";
import { Loading, Problem } from "@/components/loading";
import { MovingWater } from "@/components/moving-water";
import { ThemeChoice } from "@/components/theme-choice";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { FIELD, Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAccount } from "@/lib/account";
import { messageOf, send } from "@/lib/api";
import { useStored } from "@/lib/stored";
import { isRecovering, readerId, supabase } from "@/lib/supabase";
import { dayText, isTelegramLink, sameZone, timezones, zoneName } from "@/lib/today";
import type { CompanionSettings, Profile } from "@/lib/types";

const MINUTES = [5, 10, 15, 20, 30, 45, 60];
const PACES = new Map([
  [90, "Slow"],
  [130, "Unhurried"],
  [180, "Medium"],
  [240, "Fast"],
]);
/** `pause_days` 0 ends a pause. The server counts the days in the zone of the reader. */
type Change = Partial<Omit<CompanionSettings, "telegram" | "paused_until">> & {
  pause_days?: number;
};
/** The zone of a reader who never chose one. The server does not tell the two apart. */
const SERVER_ZONE = "Asia/Kolkata";
const NARROW = `${FIELD} h-12 max-w-xs px-3.5`;

export function Settings() {
  return (
    <div className="max-w-[60rem] space-y-16">
      <Part title="Language">
        <LanguageChoice legend="Mitro answers and briefs you in" />
      </Part>
      <Part title="Light">
        <ThemeChoice />
        <MovingWater />
      </Part>
      <Companion />
      <Part title="Privacy" id="privacy">
        <Privacy />
      </Part>
      <Part title="Account">
        <ChangePassword />
        <Button variant="quiet" className="mt-10" onClick={() => supabase.auth.signOut()}>
          Sign out
        </Button>
      </Part>
    </div>
  );
}

function Part({ title, id, children }: { title: string; id?: string; children: ReactNode }) {
  return (
    <section
      id={id}
      className="grid scroll-mt-24 gap-x-12 gap-y-5 md:grid-cols-[14rem_minmax(0,1fr)]"
    >
      <h2 className="display text-title">{title}</h2>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

/** What the reader decides about the record of their reading. */
function Privacy() {
  const { data: me, mutate } = useSWR<Profile>("/me");
  const { mutate: refresh } = useSWRConfig();
  const [clearing, setClearing] = useState(false);
  async function setConsent(history_consent: boolean) {
    try {
      await mutate(send<Profile>("PATCH", "/me", { body: { history_consent } }), {
        revalidate: false,
      });
      toast(history_consent ? "Your history can be used for research" : "Research use stopped");
    } catch (problem) {
      toast.error(messageOf(problem));
    }
  }
  async function clear() {
    setClearing(false);
    try {
      await send("DELETE", "/history");
      // Places, marks and memories went with it. No page may show an old copy.
      await refresh(() => true, undefined, { revalidate: true });
      toast("Deleted all history");
    } catch (problem) {
      toast.error(messageOf(problem));
    }
  }
  return (
    <>
      <p className="max-w-[56ch] text-pretty">
        Mitro saves your place, highlights, notes and questions, so that you can return to them.
        Your questions and voice recordings go to Sarvam AI to make the answer. We keep the text of
        a voice question, not the recording.
      </p>
      <label className="mt-6 flex cursor-pointer items-start gap-3">
        <input
          type="checkbox"
          className="accent-voice mt-0.5 size-5 shrink-0"
          disabled={!me}
          checked={Boolean(me?.history_consent_at)}
          onChange={(event) => setConsent(event.target.checked)}
        />
        <span className="max-w-[54ch] text-pretty">
          The Mitro team can use my reading history to design and test the next version. I can stop
          this at any time.
        </span>
      </label>
      <Button variant="outline" className="text-brick mt-8" onClick={() => setClearing(true)}>
        Delete all history
      </Button>
      <Dialog open={clearing} onOpenChange={setClearing}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete all history?</DialogTitle>
            <DialogDescription>
              This deletes every session, question, answer, reflection, highlight, everything that
              Mitro remembers, and your place in every book. The books stay. You cannot undo it.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose render={<Button variant="outline" />}>Keep history</DialogClose>
            <Button variant="destructive" onClick={() => void clear()}>
              Delete all history
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

function Companion() {
  const { data, error, mutate } = useSWR<CompanionSettings>("/companion/settings", {
    revalidateOnFocus: true, // The reader comes back from Telegram, where they pressed Start.
  });
  const [asked, setAsked] = useStored(`mitro:zone-asked:${readerId()}`, 0);
  const device = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const zone = data?.timezone;

  async function save(change: Change) {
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

  // Asks one time in each browser. The zone can be the choice of the reader on another device, so
  // this never changes it without a press.
  useEffect(() => {
    if (!zone || asked) return;
    setAsked(1);
    if (zone !== SERVER_ZONE || sameZone(zone, device)) return;
    toast(`Your day follows the time in ${zoneName(zone)}`, {
      id: "zone",
      duration: 12_000,
      action: {
        label: "Use this device",
        onClick: () =>
          send<CompanionSettings>("PATCH", "/companion/settings", { body: { timezone: device } })
            .then((saved) => mutate(saved, { revalidate: false }))
            .catch((problem) => toast.error(messageOf(problem))),
      },
    });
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
              className={NARROW}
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
            <Label htmlFor="pace">Your reading pace</Label>
            <select
              id="pace"
              aria-describedby="pace-help"
              className={NARROW}
              value={data.words_per_minute}
              onChange={(event) => save({ words_per_minute: Number(event.target.value) })}
            >
              {[...new Set([...PACES.keys(), data.words_per_minute])]
                .sort((a, b) => a - b)
                .map((words) => (
                  <option key={words} value={words}>
                    {PACES.get(words) ?? "Your own"}, {words} words a minute
                  </option>
                ))}
            </select>
            <p id="pace-help" className="text-soft text-small">
              Mitro uses it to say how far you get in your time. This is always approximate. Choose
              a slower pace if you do not reach the end of your plans.
            </p>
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
              className={NARROW}
              onBlur={(event) => {
                const next = event.target.value;
                if (!next) event.target.value = data.brief_at;
                else if (next !== data.brief_at) void save({ brief_at: next });
              }}
            />
            <p id="brief-at-help" className="text-soft text-small">
              When Mitro sends the briefing as a message. You can also open it on Today.
            </p>
          </div>
          <div className="space-y-2">
            <Label htmlFor="timezone">Time zone</Label>
            <select
              id="timezone"
              className={NARROW}
              value={data.timezone}
              onChange={(event) => save({ timezone: event.target.value })}
            >
              {timezones([data.timezone, device]).map((name) => (
                <option key={name} value={name}>
                  {zoneName(name)}
                </option>
              ))}
            </select>
            {!sameZone(data.timezone, device) && (
              <p>
                <button
                  type="button"
                  className="link tap text-left"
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
  save: (change: Change) => Promise<void>;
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
      toast("Telegram is disconnected. Mitro sends no more messages.");
    });

  if (!telegram.available && !telegram.linked) {
    return (
      <p className="max-w-[56ch] text-pretty">
        Messages are not set up on this server. Your briefing is on Today each day.
      </p>
    );
  }
  if (telegram.linked) {
    return (
      <div className="space-y-4">
        <label className="flex cursor-pointer items-center gap-3 py-1">
          <input
            type="checkbox"
            className="accent-voice size-5"
            checked={settings.push_enabled}
            onChange={(event) => save({ push_enabled: event.target.checked })}
          />
          Send me messages on Telegram, one a day at most
        </label>
        {settings.push_enabled && (
          <p>
            {settings.paused_until && `No messages until ${dayText(settings.paused_until)}. `}
            <button
              type="button"
              className="link tap text-left"
              onClick={() => save({ pause_days: settings.paused_until ? 0 : 7 })}
            >
              {settings.paused_until ? "Start them again now" : "Pause them for a week"}
            </button>
          </p>
        )}
        <Button variant="outline" disabled={busy} onClick={unlink}>
          Disconnect Telegram
        </Button>
      </div>
    );
  }
  return (
    <div className="max-w-[56ch] space-y-4">
      <p className="text-pretty">
        Mitro can send your briefing on Telegram once a day. It writes only after you connect, and
        you can stop it at any time.
      </p>
      {link ? (
        <>
          <a href={link} target="_blank" rel="noreferrer" className={buttonVariants()}>
            Open Telegram
          </a>
          <p role="status" className="text-soft text-small">
            Press Start in Telegram and send /yes to confirm your account. Then come back here. The
            link is only for you and works for a short time.{" "}
            <button type="button" className="link" onClick={connect}>
              Get a new link
            </button>
          </p>
        </>
      ) : (
        <Button disabled={busy} onClick={connect}>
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
            className={NARROW}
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
          className={NARROW}
        />
        <p id="next-help" className="text-soft text-small">
          8 characters or more.
        </p>
      </div>
      {problem && (
        <p role="alert" className="text-brick">
          {problem}
        </p>
      )}
      <Button type="submit" variant="outline" disabled={busy}>
        {busy ? "One moment…" : "Change password"}
      </Button>
    </form>
  );
}
