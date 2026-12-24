import { useState } from "react";
import { hrefFor } from "../nav";
import type { RoutineProposal } from "../types/lifting";
import { fetchJson, jsonBody } from "../ui/api";
import Button from "../ui/Button";
import type { ThemeConfig } from "../ui/theme";

interface Props {
  proposals: RoutineProposal[];
  theme: ThemeConfig;
}

export default function RoutineProposalCards({ proposals, theme }: Props) {
  const [statuses, setStatuses] = useState<Record<number, "idle" | "pushing" | "pushed" | "dismissed" | "error">>({});
  const [errors, setErrors] = useState<Record<number, string>>({});

  async function approve(idx: number, p: RoutineProposal) {
    setStatuses((s) => ({ ...s, [idx]: "pushing" }));
    setErrors((e) => ({ ...e, [idx]: "" }));
    try {
      const payload = {
        title: p.title,
        folder_id: p.action === "create" ? p.folder_id : null,
        notes: p.notes || "",
        exercises: p.exercises.map((ex) => ({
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
            duration_s: s.duration_s,
            distance_m: s.distance_m,
          })),
        })),
      };
      if (p.action === "update" && p.routine_id) {
        await fetchJson(`/api/routines/${p.routine_id}`, jsonBody("PUT", payload));
      } else {
        await fetchJson("/api/routines", jsonBody("POST", payload));
      }
      setStatuses((s) => ({ ...s, [idx]: "pushed" }));
    } catch (err) {
      setStatuses((s) => ({ ...s, [idx]: "error" }));
      setErrors((e) => ({
        ...e,
        [idx]: err instanceof Error ? err.message : "Could not push routine to HEVY",
      }));
    }
  }

  return (
    <div className="mt-4 space-y-3">
      {proposals.map((p, idx) => {
        const status = statuses[idx] ?? "idle";
        if (status === "dismissed") return null;
        return (
          <div
            key={idx}
            className={`rounded-xl border ${theme.accentBorder} bg-gray-900 p-4 space-y-3`}
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <span className={`text-[11px] font-semibold uppercase tracking-wider ${theme.accentClass}`}>
                  {p.action === "create" ? "Proposed New HEVY Routine" : "Proposed HEVY Routine Update"}
                </span>
                <h4 className="text-sm font-semibold text-gray-100 mt-0.5">{p.title}</h4>
              </div>
              <span className="text-xs text-gray-500 tabular-nums">
                {p.diff.exercise_count_after} exercises · {p.diff.working_sets_after} working sets
              </span>
            </div>

            {p.rationale && <p className="text-xs text-gray-400">{p.rationale}</p>}

            {/* Diff summary */}
            <div className="rounded-lg bg-gray-950/70 border border-gray-800 p-3 space-y-1.5 text-xs">
              {p.diff.added_exercises.map((line, i) => (
                <div key={`add-${i}`} className="text-green-400">
                  + {line}
                </div>
              ))}
              {p.diff.modified_exercises.map((line, i) => (
                <div key={`mod-${i}`} className="text-amber-300">
                  ~ {line}
                </div>
              ))}
              {p.diff.removed_exercises.map((line, i) => (
                <div key={`rem-${i}`} className="text-red-400 line-through">
                  - {line}
                </div>
              ))}
              {p.diff.added_exercises.length === 0 &&
                p.diff.modified_exercises.length === 0 &&
                p.diff.removed_exercises.length === 0 && (
                  <div className="text-gray-400">
                    {p.exercises.map((e) => e.title).join(" · ")}
                  </div>
                )}
            </div>

            {errors[idx] && <p className="text-xs text-red-400">{errors[idx]}</p>}

            {status === "pushed" ? (
              <div className="flex items-center justify-between text-xs text-green-400">
                <span>Pushed to HEVY and synced locally.</span>
                <a href={hrefFor("routines")} className="underline hover:text-green-300">
                  View Routines →
                </a>
              </div>
            ) : (
              <div className="flex items-center gap-2">
                <Button size="sm" loading={status === "pushing"} onClick={() => approve(idx, p)}>
                  {status === "pushing" ? "Pushing…" : "Approve & Push to HEVY"}
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={status === "pushing"}
                  onClick={() => setStatuses((s) => ({ ...s, [idx]: "dismissed" }))}
                >
                  Dismiss
                </Button>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
