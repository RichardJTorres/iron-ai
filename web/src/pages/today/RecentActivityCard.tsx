import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { hrefFor, navigate } from "../../nav";
import type { Workout } from "../../types/lifting";
import { fetchJson, jsonBody } from "../../ui/api";
import Button from "../../ui/Button";
import { formatDate, formatDuration } from "../../ui/format";
import { Notice } from "../../ui/states";
import { useTheme } from "../../ui/theme";
import { useUnits } from "../../UnitsContext";
import { handOffWorkout } from "../chatActivityHandoff";

const RPE_SCALE = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10] as const;

interface Props {
  workout: Workout | null;
  onWorkoutUpdated: (updated: Workout) => void;
}

export default function RecentActivityCard({ workout, onWorkoutUpdated }: Props) {
  const theme = useTheme();
  const units = useUnits();

  const [rpe, setRpe] = useState<number | null>(workout?.perceived_exertion ?? null);
  const [notes, setNotes] = useState(workout?.user_notes ?? "");
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [deepDiveOpen, setDeepDiveOpen] = useState(false);
  const [deepDiveLoading, setDeepDiveLoading] = useState(false);
  const [deepDiveError, setDeepDiveError] = useState<string | null>(null);

  useEffect(() => {
    setRpe(workout?.perceived_exertion ?? null);
    setNotes(workout?.user_notes ?? "");
    setSavedMsg(false);
    setSaveError(null);
    setDeepDiveOpen(false);
    setDeepDiveError(null);
  }, [workout?.id]);

  if (!workout) {
    return (
      <section className="rounded-xl border border-gray-800 bg-gray-900 p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-gray-100">Most Recent Workout</h3>
          <a href={hrefFor("workouts")} className={`text-xs ${theme.accentClass} hover:underline`}>
            All workouts →
          </a>
        </div>
        <div className="rounded-lg border border-dashed border-gray-800 bg-gray-950/40 px-4 py-6 text-center">
          <p className="text-sm text-gray-400">No HEVY workouts synced yet.</p>
          <p className="mt-1 text-xs text-gray-500">Click "Sync HEVY" above after setting HEVY_API_KEY in .env.</p>
        </div>
      </section>
    );
  }

  async function save() {
    if (!workout) return;
    setSaving(true);
    setSaveError(null);
    setSavedMsg(false);
    try {
      const updated = await fetchJson<Workout>(
        `/api/workouts/${workout.id}/notes`,
        jsonBody("PATCH", { user_notes: notes, perceived_exertion: rpe }),
      );
      onWorkoutUpdated(updated);
      setSavedMsg(true);
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : "Could not save notes");
    } finally {
      setSaving(false);
    }
  }

  async function runDeepDive(force = false) {
    if (!workout) return;
    if (workout.deep_dive_report && !force) {
      setDeepDiveOpen((o) => !o);
      return;
    }
    setDeepDiveLoading(true);
    setDeepDiveError(null);
    setDeepDiveOpen(true);
    try {
      const data = await fetchJson<{ report: string; completed_at: string; model: string }>(
        `/api/workouts/${workout.id}/deep-dive${force ? "?force=true" : ""}`,
        { method: "POST" },
      );
      onWorkoutUpdated({
        ...workout,
        deep_dive_report: data.report,
        deep_dive_completed_at: data.completed_at,
        deep_dive_model: data.model,
        has_deep_dive: true,
      });
    } catch (e) {
      setDeepDiveError(e instanceof Error ? e.message : "Deep dive failed");
    } finally {
      setDeepDiveLoading(false);
    }
  }

  return (
    <section className="rounded-xl border border-gray-800 bg-gray-900 p-5 flex flex-col gap-3.5">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <span className="text-xs font-medium text-gray-500">Most Recent Workout</span>
          <a
            href={hrefFor("workouts", workout.id)}
            className="mt-0.5 block text-base font-semibold text-gray-100 hover:underline truncate"
          >
            {workout.title}
          </a>
          <p className="text-xs text-gray-500">{formatDate(workout.local_date, "weekday")}</p>
        </div>
        <a href={hrefFor("workouts", workout.id)} className={`text-xs shrink-0 ${theme.accentClass} hover:underline`}>
          All sets →
        </a>
      </div>

      <div className="grid grid-cols-3 gap-2">
        <div className="rounded-lg bg-gray-800/70 px-3 py-2">
          <div className="text-[11px] text-gray-500">Volume</div>
          <div className="text-sm font-semibold text-gray-100 tabular-nums">
            {units.fmt(workout.total_volume_kg, "mass", { decimals: 0 })}
          </div>
        </div>
        <div className="rounded-lg bg-gray-800/70 px-3 py-2">
          <div className="text-[11px] text-gray-500">Working Sets</div>
          <div className="text-sm font-semibold text-gray-100 tabular-nums">
            {workout.total_working_sets}
            <span className="text-xs font-normal text-gray-500"> · {workout.exercises.length} ex</span>
          </div>
        </div>
        <div className="rounded-lg bg-gray-800/70 px-3 py-2">
          <div className="text-[11px] text-gray-500">Duration</div>
          <div className="text-sm font-semibold text-gray-100 tabular-nums">
            {formatDuration(workout.duration_s)}
          </div>
        </div>
      </div>

      {workout.summary && <p className="text-xs text-gray-400 leading-relaxed">{workout.summary}</p>}

      <div className="space-y-2 rounded-lg border border-gray-800/80 bg-gray-950/60 p-3">
        <div className="flex items-center justify-between text-xs">
          <span className="text-gray-400 font-medium">Session RPE (1–10)</span>
          <span className="text-gray-500">
            {rpe != null ? `RPE ${rpe}/10` : workout.avg_rpe != null ? `Set avg ${workout.avg_rpe}` : "Optional"}
          </span>
        </div>
        <div className="grid grid-cols-10 gap-1">
          {RPE_SCALE.map((n) => (
            <button
              key={n}
              type="button"
              onClick={() => {
                setRpe((p) => (p === n ? null : n));
                setSavedMsg(false);
              }}
              className={`h-7 rounded text-xs font-medium transition-colors ${
                rpe === n ? `${theme.accentButton} text-white` : "bg-gray-800 text-gray-400 hover:bg-gray-700"
              }`}
            >
              {n}
            </button>
          ))}
        </div>
        <textarea
          rows={2}
          value={notes}
          onChange={(e) => {
            setNotes(e.target.value);
            setSavedMsg(false);
          }}
          placeholder="Quick note for your coach (bar speed, joint feel, sleep…)"
          className={`w-full rounded-md bg-gray-900 border border-gray-700 px-2.5 py-1.5 text-xs text-gray-200 placeholder-gray-600 focus:outline-none ${theme.accentFocus}`}
        />
        <div className="flex items-center gap-2">
          <Button size="sm" variant="secondary" loading={saving} onClick={save}>
            Save
          </Button>
          {savedMsg && <span className="text-xs text-green-400">Saved</span>}
          {saveError && <span className="text-xs text-red-400">{saveError}</span>}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          variant={workout.deep_dive_report ? "secondary" : "primary"}
          loading={deepDiveLoading}
          onClick={() => runDeepDive(false)}
        >
          {deepDiveLoading
            ? "Analyzing…"
            : workout.deep_dive_report
              ? deepDiveOpen
                ? "Hide Deep Dive"
                : "View Deep Dive"
              : "Run Deep Dive"}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          className="ml-auto"
          onClick={() => {
            handOffWorkout({
              id: workout.id,
              title: workout.title,
              local_date: workout.local_date,
              has_deep_dive: Boolean(workout.deep_dive_report),
            });
            navigate("chat");
          }}
        >
          Discuss in chat →
        </Button>
      </div>

      {deepDiveError && <Notice tone="error">{deepDiveError}</Notice>}
      {deepDiveOpen && workout.deep_dive_report && !deepDiveLoading && (
        <div className="rounded-lg border border-gray-800 bg-gray-950/80 p-3.5 max-h-80 overflow-y-auto coach-message text-xs text-gray-300">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{workout.deep_dive_report}</ReactMarkdown>
        </div>
      )}
    </section>
  );
}
