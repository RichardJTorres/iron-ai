// Pure helpers for the Iron AI Today dashboard. Zero runtime imports so node:test runs directly.

import type { WorkoutHandoff } from "../chatActivityHandoff";

export interface PromptStarter {
  id: string;
  label: string;
  subtitle: string;
  draft: string;
  attachWorkout?: WorkoutHandoff;
}

export interface LiftingPromptContext {
  todayStr: string;
  recentWorkout: { id: string; title: string; local_date: string; has_deep_dive?: boolean } | null;
  hasHighRpeFlag: boolean;
  hasImbalanceFlag: boolean;
  routineCount: number;
}

const MS_PER_DAY = 86_400_000;

export function daysBetween(fromIso: string, toIso: string): number {
  const a = new Date(`${fromIso}T12:00:00Z`).getTime();
  const b = new Date(`${toIso}T12:00:00Z`).getTime();
  if (Number.isNaN(a) || Number.isNaN(b)) return 0;
  return Math.round((b - a) / MS_PER_DAY);
}

export function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

export function formatGreeting(hour: number): string {
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

function relativeDay(dateStr: string, todayStr: string): string {
  const diff = daysBetween(dateStr, todayStr);
  if (diff === 0) return "today";
  if (diff === 1) return "yesterday";
  if (diff > 1 && diff <= 6) return `${diff} days ago`;
  return dateStr;
}

export function buildLiftingStarters(ctx: LiftingPromptContext): PromptStarter[] {
  const starters: PromptStarter[] = [];

  if (ctx.recentWorkout && ctx.recentWorkout.local_date) {
    const age = daysBetween(ctx.recentWorkout.local_date, ctx.todayStr);
    if (age >= 0 && age <= 5) {
      const when = relativeDay(ctx.recentWorkout.local_date, ctx.todayStr);
      starters.push({
        id: "debrief-recent",
        label: `Debrief ${ctx.recentWorkout.title.slice(0, 26)}`,
        subtitle: `Logged ${when}`,
        draft: `Debrief my "${ctx.recentWorkout.title}" session from ${when}. How did my top sets and volume look, and what targets should I hit next time?`,
        attachWorkout: {
          id: ctx.recentWorkout.id,
          title: ctx.recentWorkout.title,
          local_date: ctx.recentWorkout.local_date,
          has_deep_dive: ctx.recentWorkout.has_deep_dive,
        },
      });
    }
  }

  if (ctx.hasHighRpeFlag) {
    starters.push({
      id: "deload-check",
      label: "Should I deload this week?",
      subtitle: "High recent RPE flagged",
      draft: "My recent sessions show sustained high RPE. Should I run a deload week, and can you propose deload versions of my HEVY routines?",
    });
  }

  if (ctx.hasImbalanceFlag) {
    starters.push({
      id: "balance-check",
      label: "Fix muscle-group balance",
      subtitle: "Push/pull or lower-body skew flagged",
      draft: "Check my 4-week muscle-group volume balance and suggest routine adjustments to bring lagging muscles up.",
    });
  }

  if (ctx.routineCount > 0) {
    starters.push({
      id: "tune-routine",
      label: "Tune my HEVY routines",
      subtitle: "Propose weight/rep progressions",
      draft: "Review my active HEVY routines against my recent workouts and propose concrete load or rep progressions I can push to HEVY.",
    });
  }

  starters.push({
    id: "strength-progress",
    label: "Review my strength trends",
    subtitle: "e1RM progress, PRs & weekly sets",
    draft: "How are my compound lift e1RMs and weekly muscle-group sets trending over the last month?",
  });

  starters.push({
    id: "next-session",
    label: "Plan my next workout",
    subtitle: "Target sets, reps & RPE",
    draft: "Based on my recent workouts and recovery, what should I train next and what targets should I aim for?",
  });

  return starters.slice(0, 4);
}
