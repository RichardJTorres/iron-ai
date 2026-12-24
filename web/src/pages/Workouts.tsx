import { useCallback, useEffect, useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { navigate } from "../nav";
import type { Workout, WorkoutSet } from "../types/lifting";
import { fetchJson, jsonBody } from "../ui/api";
import Badge from "../ui/Badge";
import Button from "../ui/Button";
import { formatDate, formatDuration } from "../ui/format";
import PageHeader from "../ui/PageHeader";
import { EmptyState, ErrorState, LoadingState, Notice } from "../ui/states";
import { useTheme } from "../ui/theme";
import { useUnits } from "../UnitsContext";
import { handOffWorkout } from "./chatActivityHandoff";
import { formatSyncFreshness } from "./syncFreshness";

interface Props {
  lastSyncAt: string | null;
  onSynced: () => void;
  routeParam: string | null;
}

const RPE_SCALE = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10] as const;

function formatMuscle(raw: string | null | undefined): string {
  if (!raw) return "";
  return raw.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function SetRow({ set, idx, fmtMass }: { set: WorkoutSet; idx: number; fmtMass: (kg: number) => string }) {
  const isWarmup = set.set_type === "warmup";
  const weightStr = set.weight_kg != null ? fmtMass(set.weight_kg) : "BW";
  const repsStr =
    set.reps != null
      ? `× ${set.reps}`
      : set.duration_s != null
        ? `× ${set.duration_s}s`
        : set.distance_m != null
          ? `× ${Math.round(set.distance_m)}m`
          : "";

  return (
    <div
      className={`grid grid-cols-[2rem_1fr_auto_auto] items-center gap-2 px-2.5 py-1.5 text-xs rounded ${
        isWarmup ? "text-gray-500 bg-gray-900/40" : "text-gray-200 bg-gray-800/50"
      }`}
    >
      <span className="font-mono text-gray-500">{isWarmup ? "W" : idx}</span>
      <span className="font-medium tabular-nums">
        {weightStr} {repsStr}
        {set.set_type !== "normal" && set.set_type !== "warmup" && (
          <span className="ml-1.5 text-[10px] uppercase tracking-wide text-amber-400">
            {set.set_type}
          </span>
        )}
      </span>
      <span className="text-gray-400 tabular-nums">
        {set.rpe != null ? `RPE ${set.rpe}` : ""}
      </span>
      <span className="text-gray-500 tabular-nums text-[11px]">
        {set.e1rm_kg != null ? `e1RM ${fmtMass(set.e1rm_kg)}` : ""}
      </span>
    </div>
  );
}

export default function Workouts({ lastSyncAt, onSynced, routeParam }: Props) {
  const theme = useTheme();
  const units = useUnits();
  const [workouts, setWorkouts] = useState<Workout[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [muscleFilter, setMuscleFilter] = useState("");
  const [syncing, setSyncing] = useState(false);

  const [selectedId, setSelectedId] = useState<string | null>(routeParam);
  const [notesDraft, setNotesDraft] = useState("");
  const [rpeDraft, setRpeDraft] = useState<number | null>(null);
  const [savingNotes, setSavingNotes] = useState(false);
  const [notesSaved, setNotesSaved] = useState(false);
  const [deepDiveLoading, setDeepDiveLoading] = useState(false);
  const [deepDiveError, setDeepDiveError] = useState<string | null>(null);

  useEffect(() => {
    setSelectedId(routeParam);
  }, [routeParam]);

  const loadWorkouts = useCallback(() => {
    setLoading(true);
    setError(null);
    fetchJson<{ workouts: Workout[] }>("/api/workouts")
      .then((d) => setWorkouts(d.workouts))
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load workouts"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(loadWorkouts, [loadWorkouts]);

  const selected = useMemo(
    () => workouts.find((w) => w.id === selectedId) ?? null,
    [workouts, selectedId],
  );

  useEffect(() => {
    setNotesDraft(selected?.user_notes ?? "");
    setRpeDraft(selected?.perceived_exertion ?? null);
    setNotesSaved(false);
    setDeepDiveError(null);
  }, [selected?.id]);

  const allMuscles = useMemo(() => {
    const set = new Set<string>();
    for (const w of workouts) {
      for (const m of w.primary_muscles ?? []) set.add(m);
    }
    return [...set].sort();
  }, [workouts]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return workouts.filter((w) => {
      if (muscleFilter && !(w.primary_muscles ?? []).includes(muscleFilter)) return false;
      if (!q) return true;
      if ((w.title || "").toLowerCase().includes(q)) return true;
      if ((w.local_date || "").includes(q)) return true;
      return w.exercises.some((e) => (e.title || "").toLowerCase().includes(q));
    });
  }, [workouts, query, muscleFilter]);

  async function handleSync() {
    setSyncing(true);
    try {
      await fetchJson("/api/sync", { method: "POST" });
      onSynced();
      loadWorkouts();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Sync failed");
    } finally {
      setSyncing(false);
    }
  }

  async function saveNotes() {
    if (!selected) return;
    setSavingNotes(true);
    setNotesSaved(false);
    try {
      const updated = await fetchJson<Workout>(
        `/api/workouts/${selected.id}/notes`,
        jsonBody("PATCH", { user_notes: notesDraft, perceived_exertion: rpeDraft }),
      );
      setWorkouts((prev) =>
        prev.map((w) => (w.id === updated.id ? { ...updated, is_pr_session: w.is_pr_session } : w)),
      );
      setNotesSaved(true);
    } catch (e) {
      setDeepDiveError(e instanceof Error ? e.message : "Could not save notes");
    } finally {
      setSavingNotes(false);
    }
  }

  async function runDeepDive(force = false) {
    if (!selected) return;
    setDeepDiveLoading(true);
    setDeepDiveError(null);
    try {
      const data = await fetchJson<{ report: string; completed_at: string; model: string }>(
        `/api/workouts/${selected.id}/deep-dive${force ? "?force=true" : ""}`,
        { method: "POST" },
      );
      setWorkouts((prev) =>
        prev.map((w) =>
          w.id === selected.id
            ? {
                ...w,
                deep_dive_report: data.report,
                deep_dive_completed_at: data.completed_at,
                deep_dive_model: data.model,
                has_deep_dive: true,
              }
            : w,
        ),
      );
    } catch (e) {
      setDeepDiveError(e instanceof Error ? e.message : "Deep dive failed");
    } finally {
      setDeepDiveLoading(false);
    }
  }

  function discussInChat(w: Workout) {
    handOffWorkout({
      id: w.id,
      title: w.title,
      local_date: w.local_date,
      has_deep_dive: Boolean(w.deep_dive_report),
    });
    navigate("chat");
  }

  const fmtMass = (kg: number) => units.fmt(kg, "mass", { decimals: 1 });
  const fmtVol = (kg: number) => units.fmt(kg, "mass", { decimals: 0 });

  return (
    <div className="flex h-full overflow-hidden">
      {/* Main list */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <div className="px-6 pt-6 pb-4 border-b border-gray-800 space-y-3">
          <PageHeader
            title="Workouts"
            subtitle={`${workouts.length} HEVY session${workouts.length === 1 ? "" : "s"} · ${formatSyncFreshness(lastSyncAt)}`}
            actions={
              <Button size="sm" variant="secondary" loading={syncing} onClick={handleSync}>
                {syncing ? "Syncing…" : "Sync HEVY"}
              </Button>
            }
          />
          <div className="flex flex-wrap gap-2">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search workout title, exercise, or date…"
              className={`flex-1 min-w-[200px] rounded-lg bg-gray-900 border border-gray-700 px-3 py-1.5 text-sm text-gray-100 placeholder-gray-500 focus:outline-none ${theme.accentFocus}`}
            />
            {allMuscles.length > 0 && (
              <select
                value={muscleFilter}
                onChange={(e) => setMuscleFilter(e.target.value)}
                className="rounded-lg bg-gray-900 border border-gray-700 px-3 py-1.5 text-sm text-gray-300"
              >
                <option value="">All muscle groups</option>
                {allMuscles.map((m) => (
                  <option key={m} value={m}>{formatMuscle(m)}</option>
                ))}
              </select>
            )}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-4">
          {loading ? (
            <LoadingState label="Loading workouts…" />
          ) : error ? (
            <ErrorState message={error} onRetry={loadWorkouts} />
          ) : filtered.length === 0 ? (
            <EmptyState>
              {workouts.length === 0
                ? "No HEVY workouts synced yet. Add HEVY_API_KEY in .env and click Sync HEVY."
                : "No workouts match your filter."}
            </EmptyState>
          ) : (
            <div className="space-y-2">
              {filtered.map((w) => {
                const isSelected = w.id === selectedId;
                const rpeVal = w.perceived_exertion ?? w.avg_rpe;
                return (
                  <button
                    key={w.id}
                    onClick={() => navigate("workouts", w.id, { replace: Boolean(selectedId) })}
                    className={`w-full text-left rounded-xl border p-4 transition-colors ${
                      isSelected
                        ? `${theme.accentBorderSelected} bg-gray-900`
                        : "border-gray-800 bg-gray-900/70 hover:border-gray-700 hover:bg-gray-900"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-semibold text-sm text-gray-100 truncate">
                            {w.title || "Workout"}
                          </span>
                          {w.is_pr_session && <Badge tone="highlight">PR</Badge>}
                          {w.has_deep_dive && <Badge tone="neutral">Deep Dive</Badge>}
                        </div>
                        <p className="text-xs text-gray-500 mt-0.5">
                          {formatDate(w.local_date, "weekday")}
                          {w.primary_muscles?.length > 0 && (
                            <> · {w.primary_muscles.slice(0, 4).map(formatMuscle).join(", ")}</>
                          )}
                        </p>
                      </div>
                      <div className="flex items-center gap-4 text-right shrink-0 tabular-nums">
                        <div>
                          <div className="text-xs text-gray-500">Volume</div>
                          <div className="text-sm font-semibold text-gray-100">{fmtVol(w.total_volume_kg)}</div>
                        </div>
                        <div>
                          <div className="text-xs text-gray-500">Sets</div>
                          <div className="text-sm font-semibold text-gray-200">{w.total_working_sets}</div>
                        </div>
                        <div className="hidden sm:block">
                          <div className="text-xs text-gray-500">Duration</div>
                          <div className="text-sm text-gray-300">{formatDuration(w.duration_s)}</div>
                        </div>
                        <div className="hidden sm:block">
                          <div className="text-xs text-gray-500">RPE</div>
                          <div className="text-sm text-gray-300">{rpeVal != null ? rpeVal : "—"}</div>
                        </div>
                      </div>
                    </div>
                    {w.summary && (
                      <p className="mt-2 text-xs text-gray-400 line-clamp-1">{w.summary}</p>
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Slide-out detail panel */}
      {selected && (
        <aside className="w-full md:w-[460px] lg:w-[520px] shrink-0 border-l border-gray-800 bg-gray-950 flex flex-col overflow-hidden">
          <div className="px-5 py-4 border-b border-gray-800 flex items-start justify-between gap-3">
            <div className="min-w-0">
              <h3 className="text-base font-semibold text-gray-100 truncate">{selected.title}</h3>
              <p className="text-xs text-gray-500 mt-0.5">
                {formatDate(selected.local_date, "weekday")} · {formatDuration(selected.duration_s)} ·{" "}
                {selected.total_working_sets} working sets · {fmtVol(selected.total_volume_kg)}
              </p>
            </div>
            <button
              onClick={() => navigate("workouts")}
              aria-label="Close workout details"
              className="text-gray-500 hover:text-gray-200 p-1"
            >
              ✕
            </button>
          </div>

          <div className="flex-1 overflow-y-auto px-5 py-4 space-y-5">
            {selected.description && (
              <div className="rounded-lg border border-gray-800 bg-gray-900/60 p-3 text-xs text-gray-300">
                <span className="text-gray-500 font-medium">HEVY notes: </span>
                {selected.description}
              </div>
            )}

            {/* Exercises & Sets */}
            <div className="space-y-3">
              {selected.exercises.map((ex, i) => {
                let workingNum = 0;
                return (
                  <div key={`${ex.idx}-${i}`} className="rounded-lg border border-gray-800 bg-gray-900/70 p-3 space-y-2">
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <div className="font-medium text-sm text-gray-100">{ex.title}</div>
                      <div className="flex items-center gap-1.5">
                        {ex.superset_id != null && (
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-purple-500/20 text-purple-300">
                            SS {ex.superset_id}
                          </span>
                        )}
                        {ex.primary_muscle_group && (
                          <span className={`text-[10px] px-1.5 py-0.5 rounded ${theme.accentBg} ${theme.accentClass}`}>
                            {formatMuscle(ex.primary_muscle_group)}
                          </span>
                        )}
                      </div>
                    </div>
                    {ex.notes && <p className="text-xs text-gray-400 italic">{ex.notes}</p>}
                    <div className="space-y-1">
                      {ex.sets.map((s, si) => {
                        if (s.set_type !== "warmup") workingNum += 1;
                        return <SetRow key={si} set={s} idx={workingNum} fmtMass={fmtMass} />;
                      })}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Session RPE & Athlete Notes */}
            <div className="rounded-lg border border-gray-800 bg-gray-900/60 p-3.5 space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-gray-400">Session RPE (1–10)</span>
                <span className="text-xs text-gray-500">
                  {rpeDraft != null ? `RPE ${rpeDraft}/10` : selected.avg_rpe != null ? `Set avg ${selected.avg_rpe}` : "Optional"}
                </span>
              </div>
              <div className="grid grid-cols-10 gap-1">
                {RPE_SCALE.map((n) => (
                  <button
                    key={n}
                    type="button"
                    onClick={() => {
                      setRpeDraft((prev) => (prev === n ? null : n));
                      setNotesSaved(false);
                    }}
                    className={`h-7 rounded text-xs font-medium transition-colors ${
                      rpeDraft === n
                        ? `${theme.accentButton} text-white`
                        : "bg-gray-800 text-gray-400 hover:bg-gray-700"
                    }`}
                  >
                    {n}
                  </button>
                ))}
              </div>
              <textarea
                rows={2}
                value={notesDraft}
                onChange={(e) => {
                  setNotesDraft(e.target.value);
                  setNotesSaved(false);
                }}
                placeholder="Notes for your coach (sleep, joint feel, bar speed…)"
                className={`w-full rounded-md bg-gray-950 border border-gray-700 px-2.5 py-1.5 text-xs text-gray-200 placeholder-gray-600 focus:outline-none ${theme.accentFocus}`}
              />
              <div className="flex items-center gap-2">
                <Button size="sm" variant="secondary" loading={savingNotes} onClick={saveNotes}>
                  Save notes
                </Button>
                {notesSaved && <span className="text-xs text-green-400">Saved</span>}
              </div>
            </div>

            {/* Deep Dive & Coach */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  size="sm"
                  variant={selected.deep_dive_report ? "secondary" : "primary"}
                  loading={deepDiveLoading}
                  onClick={() => runDeepDive(Boolean(selected.deep_dive_report))}
                >
                  {deepDiveLoading
                    ? "Analyzing…"
                    : selected.deep_dive_report
                      ? "Regenerate Deep Dive"
                      : "Run Deep Dive"}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => discussInChat(selected)} className="ml-auto">
                  Discuss in chat →
                </Button>
              </div>
              {deepDiveError && <Notice tone="error">{deepDiveError}</Notice>}
              {selected.deep_dive_report && (
                <div className="rounded-lg border border-gray-800 bg-gray-900 p-4 coach-message text-xs text-gray-300 leading-relaxed">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{selected.deep_dive_report}</ReactMarkdown>
                </div>
              )}
            </div>
          </div>
        </aside>
      )}
    </div>
  );
}
