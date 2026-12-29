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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useAccount } from "@/lib/account";
import { messageOf, send } from "@/lib/api";
import { useStored } from "@/lib/stored";
import { isRecovering, readerId, supabase } from "@/lib/supabase";
import { dayText, isTelegramLink, sameZone, timezones, zoneName } from "@/lib/today";
import type { CompanionSettings, Profile } from "@/lib/types";

const sectionId = (title: string) => title.toLowerCase().replaceAll(" ", "-");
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
const NARROW = "max-w-xs";

export function Settings() {
  return (
    <div className="divide-rule divide-y *:py-8">
      <nav
        aria-label="Settings sections"
        className="text-small text-voice flex flex-wrap gap-x-5 pt-0! pb-4! font-medium"
      >
        {["Language", "Appearance", "Your day", "Your notes", "Privacy", "Account"].map(
          (section) => (
            <a
              key={section}
              href={`#${sectionId(section)}`}
              className="inline-flex min-h-11 items-center hover:underline"
            >
              {section}
            </a>
          ),
        )}
      </nav>
      <Part title="Language">
        <LanguageChoice legend="Mitro answers and briefs you in" />
      </Part>
      <Part title="Appearance">
        <ThemeChoice />
        <MovingWater />
      </Part>
      <Companion />
      <Part
        title="Privacy"
        about="Mitro saves your place, highlights, notes and questions. Sarvam AI processes your questions and audio. Mitro keeps transcripts and discards recordings."
      >
        <Privacy />
      </Part>
      <Part title="Account">
        <div className="flex flex-wrap gap-2 *:[form]:mb-6 *:[form]:w-full">
          <ChangePassword />
          <Button variant="outline" onClick={() => supabase.auth.signOut()}>
            Sign out
          </Button>
        </div>
      </Part>
    </div>
  );
}

/** What it is for stands at the left, and what the reader can set stands at the right. */
function Part({ title, about, children }: { title: string; about?: string; children: ReactNode }) {
  return (
    <section
      id={sectionId(title)}
      className="grid scroll-mt-5 gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(20rem,24rem)] lg:gap-x-12"
    >
      <div>
        <h2 className="display text-title">{title}</h2>
        {about && <p className="text-soft mt-3 max-w-[56ch] text-pretty">{about}</p>}
      </div>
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
      <label className="flex min-h-11 cursor-pointer items-start gap-3">
        <input
          type="checkbox"
          className="accent-voice mt-0.5 size-5 shrink-0"
          disabled={!me}
          checked={Boolean(me?.history_consent_at)}
          onChange={(event) => setConsent(event.target.checked)}
        />
        <span className="max-w-[54ch] text-pretty">
          Allow Mitro to use my reading history for research. I can withdraw consent at any time.
        </span>
      </label>
      <Button variant="outline" className="text-brick mt-6" onClick={() => setClearing(true)}>
        Delete all history
      </Button>
      <Dialog open={clearing} onOpenChange={setClearing}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete all history?</DialogTitle>
            <DialogDescription>
              Delete all reading sessions, questions, answers, highlights, notes, memories and saved
              places? Your books stay in your library. You can’t undo this.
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
            <Select
              id="minutes"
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
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="pace">Your reading pace</Label>
            <Select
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
            </Select>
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
              Applies to Telegram delivery.
            </p>
          </div>
          <div className="space-y-2">
            <Label htmlFor="timezone">Time zone</Label>
            <Select
              id="timezone"
              value={data.timezone}
              onChange={(event) => save({ timezone: event.target.value })}
            >
              {timezones([data.timezone, device]).map((name) => (
                <option key={name} value={name}>
                  {zoneName(name)}
                </option>
              ))}
            </Select>
            {!sameZone(data.timezone, device) && (
              <Button
                variant="ghost"
                className="-ml-5 h-auto min-h-11 text-left whitespace-normal"
                onClick={() => save({ timezone: device })}
              >
                Use the zone of this device, {device.replaceAll("_", " ")}
              </Button>
            )}
          </div>
        </div>
      </Part>
      <Part
        title="Your notes"
        about="After you leave, Mitro reads what you said and looks for connections. When this is off, it does so only while you use the app."
      >
        <label className="flex min-h-11 cursor-pointer items-start gap-3">
          <input
            type="checkbox"
            className="accent-voice mt-0.5 size-5 shrink-0"
            checked={data.dreams_enabled}
            onChange={(event) => save({ dreams_enabled: event.target.checked })}
          />
          Think about my notes while I am away
        </label>
      </Part>
      <Part
        title="Messages"
        about={
          data.telegram.available || data.telegram.linked
            ? "Connect Telegram for daily briefings. Disconnect at any time."
            : undefined
        }
      >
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
      toast("Telegram disconnected");
    });

  if (!telegram.available && !telegram.linked) {
    return <p className="text-pretty">Telegram is unavailable. See Today for your briefing.</p>;
  }
  if (telegram.linked) {
    return (
      <div className="space-y-4">
        <label className="flex min-h-11 cursor-pointer items-start gap-3">
          <input
            type="checkbox"
            className="accent-voice mt-0.5 size-5 shrink-0"
            checked={settings.push_enabled}
            onChange={(event) => save({ push_enabled: event.target.checked })}
          />
          Send me messages on Telegram, one a day at most
        </label>
        {settings.push_enabled && settings.paused_until && (
          <p>No messages until {dayText(settings.paused_until)}.</p>
        )}
        <div className="flex flex-wrap gap-2">
          {settings.push_enabled && (
            <Button
              variant="outline"
              onClick={() => save({ pause_days: settings.paused_until ? 0 : 7 })}
            >
              {settings.paused_until ? "Start them again now" : "Pause them for a week"}
            </Button>
          )}
          <Button variant="outline" disabled={busy} onClick={unlink}>
            Disconnect Telegram
          </Button>
        </div>
      </div>
    );
  }
  if (!link) {
    return (
      <Button variant="outline" disabled={busy} onClick={connect}>
        Connect Telegram
      </Button>
    );
  }
  return (
    <div className="space-y-4">
      <a href={link} target="_blank" rel="noreferrer" className={buttonVariants()}>
        Open Telegram
      </a>
      <p role="status" className="text-soft text-small text-pretty">
        Press Start in Telegram and send /yes to confirm your account. Then come back here. The link
        is only for you and works for a short time.
      </p>
      <Button variant="ghost" className="-ml-5" disabled={busy} onClick={connect}>
        Get a new link
      </Button>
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
  const [open, setOpen] = useState(false);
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
      setOpen(false);
      toast("Password changed");
    }
    setBusy(false);
  }

  // A link from an email comes here to set a new password, so then the form is open.
  if (!open && !recovering) {
    return (
      <Button variant="outline" onClick={() => setOpen(true)}>
        Change password
      </Button>
    );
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
            autoFocus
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
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={busy}>
          {busy ? "One moment…" : "Save new password"}
        </Button>
        {!recovering && (
          <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}
