import { hrefFor } from "../../nav";
import type { PersonalRecord, StrengthState } from "../../types/lifting";
import Badge from "../../ui/Badge";
import { useTheme } from "../../ui/theme";
import { useUnits } from "../../UnitsContext";

interface Props {
  state: StrengthState | null;
  records: PersonalRecord[];
  workoutCount: number;
  routineCount: number;
}

export default function StatusStrip({ state, records, workoutCount, routineCount }: Props) {
  const theme = useTheme();
  const units = useUnits();
  const latestPr = records.find((r) => r.is_new) ?? records[0] ?? null;
  const flagCount = state?.flags.length ?? 0;

  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
      <a
        href={hrefFor("analytics", "muscles")}
        className="rounded-xl border border-gray-800 bg-gray-900 p-4 hover:border-gray-700 transition-colors"
      >
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium uppercase tracking-wide text-gray-500">4-Week Volume</span>
          {flagCount > 0 && <Badge tone="warning">{flagCount} flag{flagCount === 1 ? "" : "s"}</Badge>}
        </div>
        <div className="mt-1.5 flex items-baseline gap-2">
          <span className={`text-xl font-bold tabular-nums ${theme.accentClass}`}>
            {state ? `${state.recent_4w.sets_per_wk}` : "—"}
          </span>
          <span className="text-xs text-gray-400">hard sets / wk</span>
        </div>
        <p className="mt-1 text-xs text-gray-500 tabular-nums">
          {state
            ? `${state.recent_4w.sessions_per_wk} sessions/wk · ${units.fmt(state.recent_4w.volume_kg_per_wk, "mass", { decimals: 0 })}/wk`
            : `${workoutCount} workouts logged`}
        </p>
      </a>

      <a
        href={hrefFor("analytics", "records")}
        className="rounded-xl border border-gray-800 bg-gray-900 p-4 hover:border-gray-700 transition-colors"
      >
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium uppercase tracking-wide text-gray-500">Strength PRs</span>
          {records.some((r) => r.is_new) && <Badge tone="highlight">New PR</Badge>}
        </div>
        {latestPr ? (
          <>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className={`text-lg font-semibold tabular-nums ${theme.accentClass}`}>
                {latestPr.formatted}
              </span>
              <span className="text-xs text-gray-400 truncate">{latestPr.label}</span>
            </div>
            <p className="mt-1 text-xs text-gray-500">
              {records.length} tracked record{records.length === 1 ? "" : "s"} →
            </p>
          </>
        ) : (
          <>
            <div className="mt-1.5 text-lg font-semibold text-gray-200">{workoutCount} sessions</div>
            <p className="mt-1 text-xs text-gray-500">PRs unlock after 4+ workouts across 14 days</p>
          </>
        )}
      </a>

      <a
        href={hrefFor("routines")}
        className="rounded-xl border border-gray-800 bg-gray-900 p-4 hover:border-gray-700 transition-colors"
      >
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium uppercase tracking-wide text-gray-500">HEVY Routines</span>
        </div>
        <div className="mt-1.5 text-xl font-bold text-gray-100 tabular-nums">
          {routineCount}
        </div>
        <p className="mt-1 text-xs text-gray-500">
          Browse, edit &amp; push templates to HEVY →
        </p>
      </a>
    </div>
  );
}
