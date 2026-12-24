import { useCallback, useEffect, useMemo, useState } from "react";
import { hrefFor } from "../../nav";
import type { AnalyticsPayload, Routine, Workout } from "../../types/lifting";
import { fetchJson, jsonBody } from "../../ui/api";
import Button from "../../ui/Button";
import { formatDate } from "../../ui/format";
import { ErrorState, LoadingState, Notice } from "../../ui/states";
import { useTheme } from "../../ui/theme";
import { formatSyncFreshness } from "../syncFreshness";
import PromptStartersCard from "./PromptStartersCard";
import { buildLiftingStarters, formatGreeting } from "./prompts";
import RecentActivityCard from "./RecentActivityCard";
import StatusStrip from "./StatusStrip";

interface Props {
  lastSyncAt: string | null;
  onSynced: () => void;
}

function todayIso(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export default function TodayPage({ lastSyncAt, onSynced }: Props) {
  const theme = useTheme();
  const todayStr = useMemo(() => todayIso(), []);
  const greeting = useMemo(() => formatGreeting(new Date().getHours()), []);

  const [refreshKey, setRefreshKey] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [workouts, setWorkouts] = useState<Workout[]>([]);
  const [routines, setRoutines] = useState<Routine[]>([]);
  const [analytics, setAnalytics] = useState<AnalyticsPayload | null>(null);

  const [syncing, setSyncing] = useState(false);
  const [syncNotice, setSyncNotice] = useState<{ tone: "info" | "success" | "error"; text: string } | null>(null);

  // Quick daily readiness check-in
  const [sleep, setSleep] = useState<number | null>(null);
  const [soreness, setSoreness] = useState<number | null>(null);
  const [niggle, setNiggle] = useState(false);
  const [readinessSaving, setReadinessSaving] = useState(false);
  const [readinessSaved, setReadinessSaved] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [wRes, rRes, aRes, rdRes] = await Promise.all([
        fetchJson<{ workouts: Workout[] }>("/api/workouts"),
        fetchJson<{ routines: Routine[] }>("/api/routines"),
        fetchJson<AnalyticsPayload>("/api/analytics"),
        fetchJson<{ entry: { sleep_quality: number | null; soreness: number | null; niggle: boolean } | null }>(
          `/api/readiness/${todayStr}`,
        ),
      ]);
      setWorkouts(wRes.workouts);
      setRoutines(rRes.routines);
      setAnalytics(aRes);
      if (rdRes.entry) {
        setSleep(rdRes.entry.sleep_quality);
        setSoreness(rdRes.entry.soreness);
        setNiggle(Boolean(rdRes.entry.niggle));
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load dashboard");
    } finally {
      setLoading(false);
    }
  }, [todayStr]);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  async function handleSync() {
    setSyncing(true);
    setSyncNotice(null);
    try {
      const res = await fetchJson<{ workouts_upserted: number; routines_synced: number }>("/api/sync", {
        method: "POST",
      });
      setSyncNotice({
        tone: "success",
        text: `Synced ${res.workouts_upserted} workout${res.workouts_upserted === 1 ? "" : "s"} and ${res.routines_synced} routine${res.routines_synced === 1 ? "" : "s"}.`,
      });
      setRefreshKey((k) => k + 1);
      onSynced();
    } catch (e) {
      setSyncNotice({ tone: "error", text: e instanceof Error ? e.message : "Sync failed" });
    } finally {
      setSyncing(false);
    }
  }

  async function saveReadiness() {
    if (sleep == null && soreness == null && !niggle) return;
    setReadinessSaving(true);
    setReadinessSaved(false);
    try {
      await fetchJson(
        `/api/readiness/${todayStr}`,
        jsonBody("PUT", { sleep_quality: sleep, soreness, niggle, illness: false }),
      );
      setReadinessSaved(true);
    } finally {
      setReadinessSaving(false);
    }
  }

  const recentWorkout = workouts[0] ?? null;
  const starters = useMemo(
    () =>
      buildLiftingStarters({
        todayStr,
        recentWorkout: recentWorkout
          ? {
              id: recentWorkout.id,
              title: recentWorkout.title,
              local_date: recentWorkout.local_date,
              has_deep_dive: Boolean(recentWorkout.deep_dive_report),
            }
          : null,
        hasHighRpeFlag: Boolean(analytics?.state.flags.some((f) => f.kind === "high_rpe_streak")),
        hasImbalanceFlag: Boolean(analytics?.state.flags.some((f) => f.kind === "muscle_imbalance")),
        routineCount: routines.length,
      }),
    [todayStr, recentWorkout, analytics, routines.length],
  );

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-5xl mx-auto px-4 sm:px-6 py-6 space-y-5">
        <header className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <div className="flex items-center gap-2.5">
              <h2 className="text-xl font-semibold text-gray-100">{greeting}</h2>
              <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${theme.accentBg} ${theme.accentBorder} ${theme.accentClass}`}>
                Iron AI
              </span>
            </div>
            <p className="mt-0.5 text-sm text-gray-500">{formatDate(todayStr, "weekday")}</p>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-xs text-gray-500">{formatSyncFreshness(lastSyncAt)}</span>
            <Button variant="secondary" size="sm" loading={syncing} onClick={handleSync}>
              {syncing ? "Syncing…" : "Sync HEVY"}
            </Button>
          </div>
        </header>

        {syncNotice && <Notice tone={syncNotice.tone}>{syncNotice.text}</Notice>}

        {loading && workouts.length === 0 ? (
          <LoadingState label="Loading strength dashboard…" />
        ) : error ? (
          <ErrorState message={error} onRetry={() => setRefreshKey((k) => k + 1)} />
        ) : (
          <div className="space-y-5">
            <StatusStrip
              state={analytics?.state ?? null}
              records={analytics?.records ?? []}
              workoutCount={workouts.length}
              routineCount={routines.length}
            />

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
              <RecentActivityCard
                workout={recentWorkout}
                onWorkoutUpdated={(updated) =>
                  setWorkouts((prev) => prev.map((w) => (w.id === updated.id ? updated : w)))
                }
              />

              <div className="space-y-4">
                {/* Daily Readiness Quick Check-in */}
                <section className="rounded-xl border border-gray-800 bg-gray-900 p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-gray-100">Today&apos;s Readiness</h3>
                    {readinessSaved && <span className="text-xs text-green-400">Saved</span>}
                  </div>
                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div>
                      <div className="text-gray-400 mb-1.5">Sleep quality (1–5)</div>
                      <div className="flex gap-1">
                        {[1, 2, 3, 4, 5].map((n) => (
                          <button
                            key={n}
                            type="button"
                            onClick={() => { setSleep(n); setReadinessSaved(false); }}
                            className={`flex-1 h-7 rounded font-medium ${
                              sleep === n ? `${theme.accentButton} text-white` : "bg-gray-800 text-gray-400"
                            }`}
                          >
                            {n}
                          </button>
                        ))}
                      </div>
                    </div>
                    <div>
                      <div className="text-gray-400 mb-1.5">Soreness (1 fresh–5 wrecked)</div>
                      <div className="flex gap-1">
                        {[1, 2, 3, 4, 5].map((n) => (
                          <button
                            key={n}
                            type="button"
                            onClick={() => { setSoreness(n); setReadinessSaved(false); }}
                            className={`flex-1 h-7 rounded font-medium ${
                              soreness === n ? `${theme.accentButton} text-white` : "bg-gray-800 text-gray-400"
                            }`}
                          >
                            {n}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center justify-between pt-1">
                    <label className="flex items-center gap-2 text-xs text-gray-400 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={niggle}
                        onChange={(e) => { setNiggle(e.target.checked); setReadinessSaved(false); }}
                      />
                      Joint niggle / tweak today
                    </label>
                    <Button
                      size="sm"
                      variant="secondary"
                      loading={readinessSaving}
                      disabled={sleep == null && soreness == null && !niggle}
                      onClick={saveReadiness}
                    >
                      Save check-in
                    </Button>
                  </div>
                </section>

                {/* Active Routines Preview */}
                <section className="rounded-xl border border-gray-800 bg-gray-900 p-5 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-gray-100">Active HEVY Routines</h3>
                    <a href={hrefFor("routines")} className={`text-xs ${theme.accentClass} hover:underline`}>
                      Manage →
                    </a>
                  </div>
                  {routines.length === 0 ? (
                    <p className="text-xs text-gray-500">No routines cached yet. Sync HEVY to pull your split.</p>
                  ) : (
                    <ul className="divide-y divide-gray-800/70">
                      {routines.slice(0, 4).map((r) => (
                        <li key={r.id} className="py-1.5 flex items-center justify-between text-xs">
                          <span className="text-gray-200 font-medium truncate">{r.title}</span>
                          <span className="text-gray-500 shrink-0">{r.exercises.length} exercises</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              </div>
            </div>

            <PromptStartersCard starters={starters} />
          </div>
        )}
      </div>
    </div>
  );
}
