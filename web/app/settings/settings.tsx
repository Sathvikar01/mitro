"use client";

import Link from "next/link";
import { type ReactNode, useEffect, useState } from "react";
import { toast } from "sonner";
import useSWR, { useSWRConfig } from "swr";

import { keepPath } from "@/components/keep-guest";
import { LanguageChoice } from "@/components/language-choice";
import { Loading, Problem } from "@/components/loading";
import { MovingWater } from "@/components/moving-water";
import { PageHead } from "@/components/page-head";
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
import { TAB, TabRow } from "@/components/ui/tab-row";
import { useAccount } from "@/lib/account";
import { messageOf, send } from "@/lib/api";
import { useStored } from "@/lib/stored";
import { isRecovering, readerId, supabase } from "@/lib/supabase";
import { dayText, isTelegramLink, minutesText, sameZone, zoneName } from "@/lib/today";
import type { CompanionSettings, Profile } from "@/lib/types";
import { fill, useWords } from "@/lib/words";
import { SETTINGS, SHARED } from "@/lib/words/pages";

import { DeleteAccount, SignOut } from "./leave";
import { TimeZone } from "./time-zone";

/** The names of the sections, and their places in the address. */
const SECTIONS = {
  language: "language",
  appearance: "appearance",
  day: "your-day",
  notes: "your-notes",
  messages: "messages",
  privacy: "privacy",
  account: "account",
} as const;
type Section = keyof typeof SECTIONS;
const MINUTES = [5, 10, 15, 20, 30, 45, 60];
const YEARLY_BOOKS = [0, 3, 6, 12, 24, 36, 52];
const PACES = new Map([
  [90, "slow"],
  [130, "unhurried"],
  [180, "medium"],
  [240, "fast"],
] as const);
/** `pause_days` 0 ends a pause. The server counts the days in the zone of the reader. */
type Change = Partial<Omit<CompanionSettings, "telegram" | "paused_until">> & {
  pause_days?: number;
};
/** The zone of a reader who never chose one. The server does not tell the two apart. */
const SERVER_ZONE = "Asia/Kolkata";
const NARROW = "w-full sm:max-w-xs";

const SETTINGS_PATH = "/companion/settings";
/** Messages and their time only mean something when Telegram can send them. */
const sends = (settings: CompanionSettings | undefined) =>
  Boolean(settings?.telegram.available || settings?.telegram.linked);

export function SettingsHead() {
  const { t, lang } = useWords(SETTINGS);
  return (
    <div lang={lang}>
      <PageHead title={t.title} />
    </div>
  );
}

export function Settings() {
  const { t, lang } = useWords(SETTINGS);
  const { t: shared } = useWords(SHARED);
  const { data } = useSWR<CompanionSettings>(SETTINGS_PATH);
  const account = useAccount();
  const guest = account.status === "in" && account.guest;
  return (
    <div lang={lang} className="max-w-[46rem]">
      <nav aria-label={t.title}>
        <TabRow>
          {(Object.keys(SECTIONS) as Section[])
            .filter((section) => section !== "messages" || sends(data))
            .filter((section) => section !== "notes" || !guest)
            .map((section) => (
              <a key={section} href={`#${SECTIONS[section]}`} className={TAB}>
                {t[section]}
              </a>
            ))}
        </TabRow>
      </nav>
      <div className="divide-rule divide-y">
        <Part section="language">
          <LanguageChoice legend={t.answersIn} />
        </Part>
        <Part section="appearance">
          <ThemeChoice />
          <MovingWater label={t.water} />
        </Part>
        <Companion />
        <Part section="privacy">
          <Privacy />
        </Part>
        <Part section="account">
          {guest && <p className="mb-4">{t.guest}</p>}
          <div className="flex flex-wrap gap-2 *:[form]:mb-6 *:[form]:w-full">
            {guest ? (
              <Link href={keepPath("/settings")} className={buttonVariants()}>
                {shared.createAccount}
              </Link>
            ) : (
              <ChangePassword />
            )}
            <SignOut guest={guest} />
            <DeleteAccount />
          </div>
        </Part>
      </div>
    </div>
  );
}

/** The name of a section stands close at the left of what the reader can set. */
function Part({ section, children }: { section: Section; children: ReactNode }) {
  const { t } = useWords(SETTINGS);
  return (
    <section
      id={SECTIONS[section]}
      className="grid scroll-mt-5 gap-x-8 gap-y-4 py-7 md:grid-cols-[11rem_minmax(0,1fr)]"
    >
      <h2 className="display text-[1.375rem] leading-tight">{t[section]}</h2>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

/** What the reader decides about the record of their reading. */
function Privacy() {
  const { t } = useWords(SETTINGS);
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
      <p lang="en" className="text-soft mb-4 max-w-[56ch] text-pretty">
        Mitro saves your place, highlights, notes and questions. Sarvam AI processes your questions
        and audio. Mitro keeps transcripts and discards recordings.
      </p>
      <label lang="en" className="flex min-h-11 cursor-pointer items-start gap-3">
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
        {t.deleteHistory}
      </Button>
      <Dialog open={clearing} onOpenChange={setClearing}>
        <DialogContent lang="en">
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
  const { t, lang } = useWords(SETTINGS);
  const account = useAccount();
  const guest = account.status === "in" && account.guest; // Mitro does no work for an absent guest.
  const { data, error, mutate } = useSWR<CompanionSettings>(SETTINGS_PATH, {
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
      <Part section="day">
        <Problem message={messageOf(error)} onRetry={() => mutate()} />
      </Part>
    );
  }
  if (!data) {
    return (
      <Part section="day">
        <Loading label="Opening your settings" />
      </Part>
    );
  }
  return (
    <>
      <Part section="day">
        <div className="space-y-5">
          <div className="space-y-2">
            <Label htmlFor="minutes">{t.readTime}</Label>
            <Select
              id="minutes"
              value={data.daily_minutes}
              onChange={(event) => save({ daily_minutes: Number(event.target.value) })}
            >
              {[...new Set([...MINUTES, data.daily_minutes])]
                .sort((a, b) => a - b)
                .map((minutes) => (
                  <option key={minutes} value={minutes}>
                    {minutesText(minutes, lang)}
                  </option>
                ))}
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="yearly">{t.yearBooks}</Label>
            <Select
              id="yearly"
              className={NARROW}
              value={data.yearly_books}
              onChange={(event) => save({ yearly_books: Number(event.target.value) })}
            >
              {[...new Set([...YEARLY_BOOKS, data.yearly_books])]
                .sort((a, b) => a - b)
                .map((books) => (
                  <option key={books} value={books}>
                    {books === 0 ? t.noGoal : books}
                  </option>
                ))}
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="pace">{t.pace}</Label>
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
                    {fill(t.paceWords, {
                      name: t[(PACES as Map<number, "slow">).get(words) ?? "ownPace"],
                      count: words,
                    })}
                  </option>
                ))}
            </Select>
            <p id="pace-help" lang="en" className="text-soft text-small">
              Mitro uses it to say how far you get in your time. This is always approximate. Choose
              a slower pace if you do not reach the end of your plans.
            </p>
          </div>
          {sends(data) && (
            <div className="space-y-2">
              <Label htmlFor="brief-at">{t.briefTime}</Label>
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
              <p id="brief-at-help" lang="en" className="text-soft text-small">
                Applies to Telegram delivery.
              </p>
            </div>
          )}
          <div className="space-y-2">
            <Label htmlFor="timezone">{t.zone}</Label>
            <TimeZone
              id="timezone"
              value={data.timezone}
              device={device}
              onChange={(timezone) => void save({ timezone })}
            />
            {!sameZone(data.timezone, device) && (
              <Button
                variant="ghost"
                className="-ml-5 h-auto min-h-11 text-left whitespace-normal"
                onClick={() => save({ timezone: device })}
              >
                {fill(t.zoneDevice, { zone: zoneName(device) })}
              </Button>
            )}
          </div>
        </div>
      </Part>
      {!guest && (
        <Part section="notes">
          <p className="text-soft mb-3 max-w-[56ch] text-pretty">{t.notesAbout}</p>
          <label className="flex min-h-11 cursor-pointer items-start gap-3">
            <input
              type="checkbox"
              className="accent-voice mt-0.5 size-5 shrink-0"
              checked={data.dreams_enabled}
              onChange={(event) => save({ dreams_enabled: event.target.checked })}
            />
            {t.dreams}
          </label>
        </Part>
      )}
      {sends(data) && (
        <Part section="messages">
          <Messages settings={data} save={save} onChange={() => mutate()} />
        </Part>
      )}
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
  const { t } = useWords(SETTINGS);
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
            {t.disconnect}
          </Button>
        </div>
      </div>
    );
  }
  if (!link) {
    return (
      <>
        <p lang="en" className="text-soft mb-4 text-pretty">
          Connect Telegram for daily briefings. Disconnect at any time.
        </p>
        <Button variant="outline" disabled={busy} onClick={connect}>
          {t.connect}
        </Button>
      </>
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
  const { t } = useWords(SETTINGS);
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
        {t.password}
      </Button>
    );
  }
  return (
    <form
      lang="en"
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
