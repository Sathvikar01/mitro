"use client";

import Link from "next/link";
import useSWR from "swr";

import { CheckIcon, FlameIcon, FreezeIcon } from "@/components/icons";
import { Loading } from "@/components/loading";
import { shownMilestones } from "@/lib/habits";
import type { Habits as HabitsData, Milestone } from "@/lib/types";
import { fill, useWords } from "@/lib/words";
import { HABITS } from "@/lib/words/pages";

type Words = (typeof HABITS)["en"];

/** A milestone reached in the last two days still says "new". */
const FRESH_DAYS = 2;

/** Streak, today's goal, the goal of the year and milestones, as on Duolingo or Kindle. */
export function Habits() {
  const { data, error } = useSWR<HabitsData>("/companion/habits", { shouldRetryOnError: false });
  const { t, lang } = useWords(HABITS);
  if (!data) return error ? null : <Loading label={t.title} />;
  return (
    <div lang={lang} className="space-y-5">
      <Streak habits={data} t={t} />
      <GoalRing goal={data.goal} t={t} />
      <YearGoal year={data.year} t={t} />
      <Milestones habits={data} t={t} />
    </div>
  );
}

function Streak({ habits, t }: { habits: HabitsData; t: Words }) {
  const { streak } = habits;
  const lit = streak.read_today;
  const status = lit ? t.safe : streak.current > 0 ? t.keep : t.start;
  return (
    <section aria-labelledby="streak" className="space-y-2">
      <h2 id="streak" className="sr-only">
        {t.title}
      </h2>
      <div className="flex items-center gap-3">
        <span
          className={`grid size-12 place-items-center rounded-full ${lit ? "bg-brick text-on-brick" : "border-rule text-brick border"}`}
        >
          <FlameIcon className="size-7" />
        </span>
        <div>
          <p className="text-2xl leading-none font-semibold tabular-nums">
            {streak.current}{" "}
            <span className="text-soft text-sm font-normal">
              {streak.current === 1 ? t.inRowOne : t.inRow}
            </span>
          </p>
          <p
            className={`mt-1 text-sm ${streak.at_risk ? "text-brick font-medium" : "text-soft"}`}
            role={streak.at_risk ? "status" : undefined}
          >
            {status}
          </p>
        </div>
      </div>
      <p className="text-soft flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
        <span
          className="inline-flex items-center gap-1"
          title={fill(t.freezeHelp, { every: streak.freeze_every })}
        >
          <FreezeIcon className="text-aqua size-4" />
          {fill(t.freezes, { count: streak.freezes, most: streak.freezes_most })}
        </span>
        {streak.longest > 0 && <span>{fill(t.longest, { count: streak.longest })}</span>}
      </p>
      {streak.frozen.length > 0 && <p className="text-soft text-xs">{t.frozen}</p>}
    </section>
  );
}

function GoalRing({ goal, t }: { goal: HabitsData["goal"]; t: Words }) {
  const share = Math.min(1, goal.goal ? goal.minutes / goal.goal : 0);
  const done = share >= 1;
  const r = 20;
  const around = 2 * Math.PI * r;
  return (
    <section aria-labelledby="goal" className="flex items-center gap-3">
      <svg viewBox="0 0 48 48" className="size-12 shrink-0 -rotate-90" aria-hidden>
        <circle cx="24" cy="24" r={r} fill="none" strokeWidth="5" className="stroke-rule" />
        <circle
          cx="24"
          cy="24"
          r={r}
          fill="none"
          strokeWidth="5"
          strokeLinecap="round"
          className="stroke-teal transition-[stroke-dashoffset] duration-700"
          strokeDasharray={around}
          strokeDashoffset={around * (1 - share)}
        />
      </svg>
      <div>
        <h2 id="goal" className="font-medium">
          {t.goal}
        </h2>
        <p className="text-soft inline-flex items-center gap-1 text-sm">
          {done && <CheckIcon className="text-teal size-4" />}
          {done ? t.goalDone : fill(t.goalOf, { minutes: goal.minutes, goal: goal.goal })}
        </p>
      </div>
    </section>
  );
}

function YearGoal({ year, t }: { year: HabitsData["year"]; t: Words }) {
  const share = year.goal ? Math.min(1, year.finished / year.goal) : 0;
  return (
    <section aria-labelledby="year" className="space-y-1.5">
      <div className="flex items-baseline justify-between gap-2">
        <h2 id="year" className="font-medium">
          {fill(t.year, { year: year.year })}
        </h2>
        {year.goal ? (
          <span className="text-soft text-sm tabular-nums">
            {fill(t.yearOf, { count: year.finished, goal: year.goal })}
          </span>
        ) : (
          <Link href="/settings" className="link text-sm">
            {t.yearSet}
          </Link>
        )}
      </div>
      {year.goal > 0 && (
        <div
          role="progressbar"
          aria-labelledby="year"
          aria-valuemin={0}
          aria-valuemax={year.goal}
          aria-valuenow={year.finished}
          className="bg-rule h-1.5 overflow-hidden rounded-full"
        >
          <div className="bg-teal h-full rounded-full" style={{ width: `${share * 100}%` }} />
        </div>
      )}
    </section>
  );
}

export function milestoneName(milestone: Milestone, t: Words): string {
  const { kind, count } = milestone;
  if (kind === "streak") return fill(t.badgeStreak, { count });
  if (kind === "books") return count === 1 ? t.badgeBook : fill(t.badgeBooks, { count });
  return count === 1 ? t.badgeHour : fill(t.badgeHours, { count });
}

function Milestones({ habits, t }: { habits: HabitsData; t: Words }) {
  const today = Date.parse(habits.today);
  return (
    <section aria-labelledby="milestones" className="space-y-2">
      <h2 id="milestones" className="font-medium">
        {t.badges}
      </h2>
      <ul className="flex flex-wrap gap-1.5">
        {shownMilestones(habits.milestones).map((one) => {
          const reached = Boolean(one.reached_on);
          const fresh = reached && today - Date.parse(one.reached_on!) <= FRESH_DAYS * 86_400_000;
          return (
            <li
              key={`${one.kind} ${one.count}`}
              className={`rounded-full px-2.5 py-1 text-xs ${reached ? "bg-sand text-sand-text font-medium" : "border-rule text-soft border border-dashed"}`}
            >
              {milestoneName(one, t)}
              {!reached && ` · ${fill(t.progress, { now: one.now, count: one.count })}`}
              {fresh && <span className="text-brick ms-1.5 font-semibold">{t.fresh}</span>}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
