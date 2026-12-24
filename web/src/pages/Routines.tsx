import { useCallback, useEffect, useMemo, useState } from "react";
import { navigate } from "../nav";
import type { ExerciseTemplate, Routine, RoutineExercise, RoutineFolder } from "../types/lifting";
import { fetchJson, jsonBody } from "../ui/api";
import Button from "../ui/Button";
import Modal from "../ui/Modal";
import PageHeader from "../ui/PageHeader";
import { EmptyState, ErrorState, LoadingState, Notice } from "../ui/states";
import { useTheme } from "../ui/theme";
import { useUnits } from "../UnitsContext";
import { handOffDraft } from "./chatActivityHandoff";

interface Props {
  onSynced: () => void;
  routeParam: string | null;
}

function fmtTargetSets(ex: RoutineExercise, fmtMass: (kg: number) => string): string {
  const working = ex.sets.filter((s) => s.set_type !== "warmup");
  const warmups = ex.sets.length - working.length;
  const repLabels = working.map((s) =>
    s.rep_range_start != null && s.rep_range_end != null
      ? `${s.rep_range_start}-${s.rep_range_end}`
      : s.reps != null
        ? String(s.reps)
        : "—",
  );
  const repStr =
    repLabels.length > 0 && new Set(repLabels).size === 1
      ? repLabels[0]
      : repLabels.join("/") || "—";
  const weights = working.map((s) => s.weight_kg).filter((w): w is number => w != null);
  const weightStr = weights.length > 0 ? ` @ ${fmtMass(Math.max(...weights))}` : "";
  const wuStr = warmups > 0 ? ` (+${warmups}w)` : "";
  return `${working.length}×${repStr}${weightStr}${wuStr}`;
}

export default function Routines({ onSynced }: Props) {
  const theme = useTheme();
  const units = useUnits();
  const [folders, setFolders] = useState<RoutineFolder[]>([]);
  const [routines, setRoutines] = useState<Routine[]>([]);
  const [activeFolder, setActiveFolder] = useState<string>("all");
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  // Editor modal state
  const [editorOpen, setEditorOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [folderId, setFolderId] = useState<string>("");
  const [notes, setNotes] = useState("");
  const [exercises, setExercises] = useState<RoutineExercise[]>([]);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  // Exercise template search
  const [tplQuery, setTplQuery] = useState("");
  const [tplResults, setTplResults] = useState<ExerciseTemplate[]>([]);

  const loadRoutines = useCallback(() => {
    setLoading(true);
    setError(null);
    fetchJson<{ folders: RoutineFolder[]; routines: Routine[] }>("/api/routines")
      .then((d) => {
        setFolders(d.folders);
        setRoutines(d.routines);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load routines"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(loadRoutines, [loadRoutines]);

  useEffect(() => {
    if (!editorOpen) return;
    const t = setTimeout(() => {
      fetchJson<{ templates: ExerciseTemplate[] }>(
        `/api/exercise-templates?q=${encodeURIComponent(tplQuery.trim())}&limit=20`,
      )
        .then((d) => setTplResults(d.templates))
        .catch(() => setTplResults([]));
    }, 150);
    return () => clearTimeout(t);
  }, [editorOpen, tplQuery]);

  async function syncFromHevy() {
    setSyncing(true);
    setNotice(null);
    try {
      const res = await fetchJson<{ folders: number; routines: number }>("/api/routines/sync", {
        method: "POST",
      });
      setNotice({
        tone: "success",
        text: `Synced ${res.routines} routine${res.routines === 1 ? "" : "s"} across ${res.folders} folder${res.folders === 1 ? "" : "s"}.`,
      });
      loadRoutines();
      onSynced();
    } catch (e) {
      setNotice({ tone: "error", text: e instanceof Error ? e.message : "Sync failed" });
    } finally {
      setSyncing(false);
    }
  }

  function openNew() {
    setEditingId(null);
    setTitle("");
    setFolderId("");
    setNotes("");
    setExercises([]);
    setTplQuery("");
    setSaveError(null);
    setEditorOpen(true);
  }

  function openEdit(r: Routine) {
    setEditingId(r.id);
    setTitle(r.title);
    setFolderId(r.folder_id ?? "");
    setNotes(r.notes ?? "");
    setExercises(JSON.parse(JSON.stringify(r.exercises)));
    setTplQuery("");
    setSaveError(null);
    setEditorOpen(true);
  }

  function addTemplate(t: ExerciseTemplate) {
    setExercises((prev) => [
      ...prev,
      {
        exercise_template_id: t.id,
        title: t.title,
        primary_muscle_group: t.primary_muscle_group,
        notes: null,
        rest_seconds: 120,
        superset_id: null,
        sets: [
          { set_type: "normal", weight_kg: null, reps: null, rep_range_start: 8, rep_range_end: 12 },
          { set_type: "normal", weight_kg: null, reps: null, rep_range_start: 8, rep_range_end: 12 },
          { set_type: "normal", weight_kg: null, reps: null, rep_range_start: 8, rep_range_end: 12 },
        ],
      },
    ]);
    setTplQuery("");
  }

  async function saveToHevy() {
    if (!title.trim() || exercises.length === 0) {
      setSaveError("Title and at least one exercise are required.");
      return;
    }
    setSaving(true);
    setSaveError(null);
    try {
      const payload = {
        title: title.trim(),
        folder_id: !editingId && folderId ? folderId : null,
        notes: notes.trim(),
        exercises: exercises.map((ex) => ({
          exercise_template_id: ex.exercise_template_id,
          rest_seconds: ex.rest_seconds,
          superset_id: ex.superset_id,
          notes: ex.notes ?? "",
          sets: ex.sets.map((s) => ({
            set_type: s.set_type || "normal",
            weight_kg: s.weight_kg,
            reps: s.reps,
            rep_range_start: s.rep_range_start,
            rep_range_end: s.rep_range_end,
            duration_s: s.duration_s ?? null,
            distance_m: s.distance_m ?? null,
          })),
        })),
      };
      if (editingId) {
        await fetchJson(`/api/routines/${editingId}`, jsonBody("PUT", payload));
      } else {
        await fetchJson("/api/routines", jsonBody("POST", payload));
      }
      setEditorOpen(false);
      setNotice({
        tone: "success",
        text: `${editingId ? "Updated" : "Created"} "${title.trim()}" in HEVY.`,
      });
      loadRoutines();
      onSynced();
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : "Failed to push routine to HEVY");
    } finally {
      setSaving(false);
    }
  }

  function askCoachToAdjust(r: Routine) {
    handOffDraft(
      `Review my HEVY routine "${r.title}" (routine_id: ${r.id}) against my recent workouts and muscle-group volume. ` +
        "Suggest any improvements and propose the updated routine with propose_routine_change.",
    );
    navigate("chat");
  }

  const visible = useMemo(() => {
    if (activeFolder === "all") return routines;
    if (activeFolder === "unfiled") return routines.filter((r) => !r.folder_id);
    return routines.filter((r) => r.folder_id === activeFolder);
  }, [routines, activeFolder]);

  const fmtMass = (kg: number) => units.fmt(kg, "mass", { decimals: 1 });

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-5xl mx-auto px-6 py-6 space-y-5">
        <PageHeader
          title="HEVY Routines"
          subtitle="Browse, edit, and push training templates directly to HEVY — or ask your coach to propose adjustments."
          actions={
            <div className="flex items-center gap-2">
              <Button size="sm" variant="secondary" loading={syncing} onClick={syncFromHevy}>
                {syncing ? "Syncing…" : "Sync Routines"}
              </Button>
              <Button size="sm" onClick={openNew}>
                + New Routine
              </Button>
            </div>
          }
        />

        {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}

        {/* Folder pills */}
        {folders.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {[
              { id: "all", label: `All (${routines.length})` },
              ...folders.map((f) => ({
                id: f.id,
                label: `${f.title} (${routines.filter((r) => r.folder_id === f.id).length})`,
              })),
              ...(routines.some((r) => !r.folder_id) ? [{ id: "unfiled", label: "Unfiled" }] : []),
            ].map((f) => (
              <button
                key={f.id}
                onClick={() => setActiveFolder(f.id)}
                className={`px-3 py-1 rounded-full text-xs border transition-colors ${
                  activeFolder === f.id
                    ? `${theme.accentBg} ${theme.accentClass} ${theme.accentBorder}`
                    : "border-gray-800 text-gray-400 hover:border-gray-600"
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
        )}

        {loading ? (
          <LoadingState label="Loading routines…" />
        ) : error ? (
          <ErrorState message={error} onRetry={loadRoutines} />
        ) : visible.length === 0 ? (
          <EmptyState>
            No HEVY routines cached yet. Click "Sync Routines" to pull from HEVY or "+ New Routine" to build one.
          </EmptyState>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {visible.map((r) => (
              <section
                key={r.id}
                className="rounded-xl border border-gray-800 bg-gray-900 p-4 flex flex-col gap-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="font-semibold text-sm text-gray-100">{r.title}</h3>
                    {r.folder_title && (
                      <p className="text-[11px] text-gray-500 mt-0.5">{r.folder_title}</p>
                    )}
                  </div>
                  <span className="text-xs text-gray-500 tabular-nums shrink-0">
                    {r.exercises.length} exercises
                  </span>
                </div>

                {r.notes && <p className="text-xs text-gray-400 italic">{r.notes}</p>}

                <ul className="space-y-1.5 flex-1">
                  {r.exercises.map((ex, idx) => (
                    <li
                      key={`${ex.exercise_template_id}-${idx}`}
                      className="flex items-baseline justify-between gap-2 text-xs py-1 border-b border-gray-800/60 last:border-0"
                    >
                      <span className="text-gray-200 truncate">{ex.title}</span>
                      <span className="text-gray-400 tabular-nums shrink-0">
                        {fmtTargetSets(ex, fmtMass)}
                        {ex.rest_seconds ? ` · ${ex.rest_seconds}s` : ""}
                      </span>
                    </li>
                  ))}
                </ul>

                <div className="flex items-center gap-2 pt-2 border-t border-gray-800">
                  <Button size="sm" variant="secondary" onClick={() => openEdit(r)}>
                    Edit &amp; Push
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => askCoachToAdjust(r)}
                    className="ml-auto"
                  >
                    Ask coach to adjust →
                  </Button>
                </div>
              </section>
            ))}
          </div>
        )}
      </div>

      {/* Create / Edit Routine Modal */}
      {editorOpen && (
      <Modal
        onClose={() => setEditorOpen(false)}
        busy={saving}
        title={editingId ? "Edit HEVY Routine" : "New HEVY Routine"}
      >
        <div className="p-5 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="block text-xs text-gray-400">
              Title
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Upper Body A"
                className="mt-1 w-full rounded bg-gray-900 border border-gray-700 px-3 py-1.5 text-sm text-gray-100"
              />
            </label>
            {!editingId && folders.length > 0 && (
              <label className="block text-xs text-gray-400">
                Folder (optional)
                <select
                  value={folderId}
                  onChange={(e) => setFolderId(e.target.value)}
                  className="mt-1 w-full rounded bg-gray-900 border border-gray-700 px-3 py-1.5 text-sm text-gray-100"
                >
                  <option value="">No folder</option>
                  {folders.map((f) => (
                    <option key={f.id} value={f.id}>{f.title}</option>
                  ))}
                </select>
              </label>
            )}
          </div>

          <label className="block text-xs text-gray-400">
            Notes
            <input
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Optional cues or progression notes…"
              className="mt-1 w-full rounded bg-gray-900 border border-gray-700 px-3 py-1.5 text-sm text-gray-100"
            />
          </label>

          {/* Current exercises */}
          <div className="space-y-2.5">
            <div className="text-xs font-medium text-gray-400">Exercises ({exercises.length})</div>
            {exercises.map((ex, ei) => (
              <div key={ei} className="rounded-lg border border-gray-800 bg-gray-900/70 p-3 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium text-gray-100">{ex.title}</span>
                  <div className="flex items-center gap-2">
                    <label className="text-[11px] text-gray-400 flex items-center gap-1">
                      Rest(s)
                      <input
                        type="number"
                        value={ex.rest_seconds ?? ""}
                        onChange={(e) => {
                          const v = parseInt(e.target.value, 10);
                          setExercises((prev) =>
                            prev.map((item, i) =>
                              i === ei ? { ...item, rest_seconds: Number.isNaN(v) ? null : v } : item,
                            ),
                          );
                        }}
                        className="w-14 rounded bg-gray-800 border border-gray-700 px-1.5 py-0.5 text-xs text-gray-100"
                      />
                    </label>
                    <button
                      type="button"
                      onClick={() => setExercises((prev) => prev.filter((_, i) => i !== ei))}
                      className="text-xs text-red-400 hover:underline"
                    >
                      Remove
                    </button>
                  </div>
                </div>

                <div className="space-y-1">
                  {ex.sets.map((s, si) => (
                    <div key={si} className="flex items-center gap-2 text-xs">
                      <select
                        value={s.set_type}
                        onChange={(e) =>
                          setExercises((prev) =>
                            prev.map((item, i) =>
                              i === ei
                                ? {
                                    ...item,
                                    sets: item.sets.map((st, j) =>
                                      j === si ? { ...st, set_type: e.target.value } : st,
                                    ),
                                  }
                                : item,
                            ),
                          )
                        }
                        className="rounded bg-gray-800 border border-gray-700 px-1.5 py-1 text-xs text-gray-300"
                      >
                        <option value="normal">Normal</option>
                        <option value="warmup">Warmup</option>
                        <option value="dropset">Dropset</option>
                        <option value="failure">Failure</option>
                      </select>
                      <input
                        type="number"
                        step="0.5"
                        placeholder={`Weight (${units.label("mass")})`}
                        value={
                          s.weight_kg != null
                            ? Number((units.convert(s.weight_kg, "mass") ?? 0).toFixed(1))
                            : ""
                        }
                        onChange={(e) => {
                          const val = parseFloat(e.target.value);
                          const converted = Number.isNaN(val) ? null : units.toSI(val, "mass");
                          const kg = converted == null ? null : Number(converted.toFixed(2));
                          setExercises((prev) =>
                            prev.map((item, i) =>
                              i === ei
                                ? {
                                    ...item,
                                    sets: item.sets.map((st, j) => (j === si ? { ...st, weight_kg: kg } : st)),
                                  }
                                : item,
                            ),
                          );
                        }}
                        className="w-24 rounded bg-gray-800 border border-gray-700 px-2 py-1 text-gray-100"
                      />
                      <input
                        type="number"
                        placeholder="Reps"
                        value={s.reps ?? ""}
                        onChange={(e) => {
                          const val = parseInt(e.target.value, 10);
                          setExercises((prev) =>
                            prev.map((item, i) =>
                              i === ei
                                ? {
                                    ...item,
                                    sets: item.sets.map((st, j) =>
                                      j === si
                                        ? {
                                            ...st,
                                            reps: Number.isNaN(val) ? null : val,
                                            rep_range_start: Number.isNaN(val) ? st.rep_range_start : null,
                                            rep_range_end: Number.isNaN(val) ? st.rep_range_end : null,
                                          }
                                        : st,
                                    ),
                                  }
                                : item,
                            ),
                          );
                        }}
                        className="w-16 rounded bg-gray-800 border border-gray-700 px-2 py-1 text-gray-100"
                      />
                      <button
                        type="button"
                        onClick={() =>
                          setExercises((prev) =>
                            prev.map((item, i) =>
                              i === ei && item.sets.length > 1
                                ? { ...item, sets: item.sets.filter((_, j) => j !== si) }
                                : item,
                            ),
                          )
                        }
                        className="text-gray-500 hover:text-red-400"
                      >
                        ✕
                      </button>
                    </div>
                  ))}
                  <button
                    type="button"
                    onClick={() =>
                      setExercises((prev) =>
                        prev.map((item, i) =>
                          i === ei
                            ? {
                                ...item,
                                sets: [
                                  ...item.sets,
                                  {
                                    ...(item.sets[item.sets.length - 1] ?? {
                                      set_type: "normal",
                                      weight_kg: null,
                                      reps: 10,
                                      rep_range_start: null,
                                      rep_range_end: null,
                                    }),
                                  },
                                ],
                              }
                            : item,
                        ),
                      )
                    }
                    className={`text-xs ${theme.accentClass} hover:underline`}
                  >
                    + Add set
                  </button>
                </div>
              </div>
            ))}
          </div>

          {/* Search & add HEVY exercise template */}
          <div className="rounded-lg border border-gray-800 bg-gray-900/50 p-3 space-y-2">
            <div className="text-xs font-medium text-gray-400">Add Exercise from HEVY Catalog</div>
            <input
              type="text"
              value={tplQuery}
              onChange={(e) => setTplQuery(e.target.value)}
              placeholder="Search HEVY templates (e.g. Bench Press, Squat, Lat Pulldown)…"
              className="w-full rounded bg-gray-950 border border-gray-700 px-3 py-1.5 text-xs text-gray-100"
            />
            <div className="max-h-36 overflow-y-auto divide-y divide-gray-800/70">
              {tplResults.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => addTemplate(t)}
                  className="w-full text-left px-2 py-1.5 text-xs hover:bg-gray-800 flex items-center justify-between gap-2"
                >
                  <span className="text-gray-200">{t.title}</span>
                  <span className="text-[11px] text-gray-500">
                    {t.primary_muscle_group?.replace(/_/g, " ") || "other"} +
                  </span>
                </button>
              ))}
              {tplResults.length === 0 && (
                <p className="py-2 text-xs text-gray-500">
                  No templates matched. Refresh HEVY templates in Settings if empty.
                </p>
              )}
            </div>
          </div>

          {saveError && <Notice tone="error">{saveError}</Notice>}

          <div className="flex justify-end gap-2 pt-2 border-t border-gray-800">
            <Button variant="ghost" size="sm" onClick={() => setEditorOpen(false)}>
              Cancel
            </Button>
            <Button size="sm" loading={saving} onClick={saveToHevy}>
              {saving ? "Pushing to HEVY…" : "Save & Push to HEVY"}
            </Button>
          </div>
        </div>
      </Modal>
      )}
    </div>
  );
}
