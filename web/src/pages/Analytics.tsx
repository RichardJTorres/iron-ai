import { useCallback, useEffect, useMemo, useState } from "react";
import StackedBarCard, { type StackedCategory } from "../charts/StackedBarCard";
import TimeSeriesLineCard from "../charts/TimeSeriesLineCard";
import WeeklyBarCard from "../charts/WeeklyBarCard";
import { hrefFor, navigate } from "../nav";
import type { AnalyticsPayload, InsightsPayload } from "../types/lifting";
import { fetchJson } from "../ui/api";
import Badge from "../ui/Badge";
import Button from "../ui/Button";
import { formatDate } from "../ui/format";
import PageHeader from "../ui/PageHeader";
import { EmptyState, ErrorState, LoadingState, Notice } from "../ui/states";
import { useTheme } from "../ui/theme";
import { useUnits } from "../UnitsContext";
import { handOffDraft } from "./chatActivityHandoff";

type SectionId = "insights" | "muscles" | "lifts" | "volume" | "records";

const SECTIONS: { id: SectionId; label: string }[] = [
  { id: "insights", label: "Insights" },
  { id: "muscles", label: "Muscle Volume" },
  { id: "lifts", label: "Lift Progression" },
  { id: "volume", label: "Volume & Effort" },
  { id: "records", label: "Personal Records" },
];

const MUSCLE_PALETTE = [
  "#fb923c", "#60a5fa", "#4ade80", "#c084fc", "#f472b6",
  "#22d3ee", "#facc15", "#f87171", "#a3e635", "#94a3b8",
];

const STATUS_BADGE: Record<string, { label: string; cls: string }> = {
  building: { label: "Building", cls: "bg-green-500/20 text-green-400" },
  maintaining: { label: "Maintaining", cls: "bg-blue-500/20 text-blue-400" },
  peaking: { label: "Peaking", cls: "bg-purple-500/20 text-purple-400" },
  overreaching: { label: "Overreaching", cls: "bg-red-500/20 text-red-400" },
  recovering: { label: "Recovering", cls: "bg-amber-500/20 text-amber-400" },
  detraining: { label: "Detraining", cls: "bg-amber-500/20 text-amber-400" },
  not_enough_data: { label: "Building baseline", cls: "bg-gray-700 text-gray-300" },
};

function fmtMuscle(key: string): string {
  return key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export default function Analytics({ routeParam }: { routeParam: string | null }) {
  const theme = useTheme();
  const units = useUnits();
  const activeTab: SectionId = SECTIONS.some((s) => s.id === routeParam)
    ? (routeParam as SectionId)
    : "insights";

  const [includeSecondary, setIncludeSecondary] = useState(true);
  const [data, setData] = useState<AnalyticsPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Insights state
  const [insights, setInsights] = useState<InsightsPayload | null>(null);
  const [generatingInsights, setGeneratingInsights] = useState(false);
  const [insightsError, setInsightsError] = useState<string | null>(null);

  // Lift progression picker state
  const [exerciseSearch, setExerciseSearch] = useState("");
  const [selectedExerciseKey, setSelectedExerciseKey] = useState<string>("");
  const [exercisePoints, setExercisePoints] = useState<
    { date: string; best_e1rm_kg: number | null; top_weight_kg: number | null; volume_kg: number; working_sets: number }[]
  >([]);

  const loadAnalytics = useCallback(() => {
    setLoading(true);
    setError(null);
    fetchJson<AnalyticsPayload>(`/api/analytics?include_secondary=${includeSecondary}`)
      .then((res) => {
        setData(res);
        setSelectedExerciseKey((prev) => prev || res.exercises[0]?.key || "");
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load analytics"))
      .finally(() => setLoading(false));
  }, [includeSecondary]);

  useEffect(loadAnalytics, [loadAnalytics, units.system]);

  useEffect(() => {
    fetchJson<InsightsPayload>("/api/analytics/insights")
      .then(setInsights)
      .catch(() => {});
  }, [units.system]);

  useEffect(() => {
    if (!selectedExerciseKey) return;
    fetchJson<{ points: typeof exercisePoints }>(
      `/api/analytics/exercise?key=${encodeURIComponent(selectedExerciseKey)}`,
    )
      .then((d) => setExercisePoints(d.points))
      .catch(() => setExercisePoints([]));
  }, [selectedExerciseKey]);

  async function generateInsights(force = false) {
    setGeneratingInsights(true);
    setInsightsError(null);
    try {
      const res = await fetchJson<InsightsPayload>(
        `/api/analytics/insights${force ? "?force=true" : ""}`,
        { method: "POST" },
      );
      setInsights(res);
    } catch (e) {
      setInsightsError(e instanceof Error ? e.message : "Insights failed");
    } finally {
      setGeneratingInsights(false);
    }
  }

  const massLabel = units.label("mass");
  const convertMass = (kg: number) => Number((units.convert(kg, "mass") ?? kg).toFixed(1));

  const volumeSeries = useMemo(
    () =>
      (data?.weekly_volume ?? []).map((p) => ({
        ...p,
        value: Math.round(convertMass(p.value)),
        rolling_avg: Math.round(convertMass(p.rolling_avg)),
      })),
    [data, units.system],
  );

  const muscleCategories: StackedCategory[] = useMemo(
    () =>
      (data?.muscle_group_sets.categories ?? []).slice(0, 10).map((m, i) => ({
        key: m,
        label: data?.muscle_group_sets.labels?.[m] ?? fmtMuscle(m),
        color: MUSCLE_PALETTE[i % MUSCLE_PALETTE.length],
      })),
    [data],
  );

  const filteredExercises = useMemo(() => {
    const q = exerciseSearch.trim().toLowerCase();
    const list = data?.exercises ?? [];
    return q ? list.filter((e) => e.title.toLowerCase().includes(q)) : list;
  }, [data, exerciseSearch]);

  const exerciseChartData = useMemo(
    () =>
      exercisePoints.map((p) => ({
        date: p.date,
        e1rm: p.best_e1rm_kg != null ? convertMass(p.best_e1rm_kg) : null,
        top_weight: p.top_weight_kg != null ? convertMass(p.top_weight_kg) : null,
      })),
    [exercisePoints, units.system],
  );

  const selectedExerciseObj = data?.exercises.find((e) => e.key === selectedExerciseKey);

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-5xl mx-auto px-6 py-6 space-y-5">
        <PageHeader
          title="Strength Analytics"
          subtitle="Muscle-group volume, lift progression, session effort, and AI coaching insights."
        />

        {/* Sub-nav */}
        <div className="flex flex-wrap gap-1.5 border-b border-gray-800 pb-3">
          {SECTIONS.map((s) => (
            <button
              key={s.id}
              onClick={() => navigate("analytics", s.id, { replace: true })}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                activeTab === s.id
                  ? `${theme.accentBg} ${theme.accentClass}`
                  : "text-gray-400 hover:bg-gray-800 hover:text-gray-200"
              }`}
            >
              {s.label}
            </button>
          ))}
        </div>

        {loading ? (
          <LoadingState label="Computing strength analytics…" />
        ) : error ? (
          <ErrorState message={error} onRetry={loadAnalytics} />
        ) : !data || data.workout_count === 0 ? (
          <EmptyState>
            Sync your HEVY workouts in Settings to unlock strength analytics and insights.
          </EmptyState>
        ) : (
          <>
            {/* INSIGHTS */}
            {activeTab === "insights" && (
              <div className="space-y-4">
                <section className="rounded-xl border border-gray-800 bg-gray-900 p-5 space-y-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-semibold text-gray-100">Strength Coaching Insights</h3>
                    {insights?.report && STATUS_BADGE[insights.report.status] && (
                      <span
                        className={`text-[11px] font-medium px-2 py-0.5 rounded-full ${STATUS_BADGE[insights.report.status].cls}`}
                      >
                        {STATUS_BADGE[insights.report.status].label}
                      </span>
                    )}
                    {insights?.stale && insights.report && (
                      <span className="text-[11px] px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300">
                        New workouts since generated
                      </span>
                    )}
                    <Button
                      size="sm"
                      variant={insights?.report ? "ghost" : "primary"}
                      loading={generatingInsights}
                      onClick={() => generateInsights(Boolean(insights?.report))}
                      className="ml-auto"
                    >
                      {generatingInsights
                        ? "Analyzing…"
                        : insights?.report
                          ? "Refresh Insights"
                          : "Generate Insights"}
                    </Button>
                  </div>

                  {/* 4w vs 8w Stat Strip */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                    <div className="rounded-lg bg-gray-800/60 px-3 py-2.5">
                      <div className="text-[11px] text-gray-500">Sessions / wk (4w)</div>
                      <div className="text-base font-semibold text-gray-100 tabular-nums">
                        {data.state.recent_4w.sessions_per_wk}
                      </div>
                      <div className="text-[11px] text-gray-500">
                        prior 8w: {data.state.prior_8w.sessions_per_wk}/wk
                      </div>
                    </div>
                    <div className="rounded-lg bg-gray-800/60 px-3 py-2.5">
                      <div className="text-[11px] text-gray-500">Hard sets / wk (4w)</div>
                      <div className="text-base font-semibold text-gray-100 tabular-nums">
                        {data.state.recent_4w.sets_per_wk}
                      </div>
                      <div className="text-[11px] text-gray-500">
                        prior 8w: {data.state.prior_8w.sets_per_wk}/wk
                      </div>
                    </div>
                    <div className="rounded-lg bg-gray-800/60 px-3 py-2.5">
                      <div className="text-[11px] text-gray-500">Weekly tonnage (4w)</div>
                      <div className="text-base font-semibold text-gray-100 tabular-nums">
                        {units.fmt(data.state.recent_4w.volume_kg_per_wk, "mass", { decimals: 0 })}
                      </div>
                      <div className="text-[11px] text-gray-500">
                        prior 8w: {units.fmt(data.state.prior_8w.volume_kg_per_wk, "mass", { decimals: 0 })}
                      </div>
                    </div>
                    <div className="rounded-lg bg-gray-800/60 px-3 py-2.5">
                      <div className="text-[11px] text-gray-500">Avg RPE (4w)</div>
                      <div className="text-base font-semibold text-gray-100 tabular-nums">
                        {data.state.recent_4w.avg_rpe ?? "—"}
                      </div>
                      <div className="text-[11px] text-gray-500">
                        prior 8w: {data.state.prior_8w.avg_rpe ?? "—"}
                      </div>
                    </div>
                  </div>

                  {/* Deterministic Flags */}
                  {data.state.flags.map((f, idx) => (
                    <Notice key={`${f.kind}-${idx}`} tone={f.severity === "warning" ? "warning" : "info"}>
                      {f.text}
                    </Notice>
                  ))}

                  {insightsError && <Notice tone="error">{insightsError}</Notice>}

                  {insights?.report && (
                    <div className="space-y-4 pt-2 border-t border-gray-800">
                      <p className="text-sm text-gray-200">{insights.report.headline}</p>
                      {insights.report.findings.length > 0 && (
                        <div>
                          <h4 className="text-xs uppercase tracking-wide text-gray-500 mb-2">Findings</h4>
                          <ul className="space-y-2">
                            {insights.report.findings.map((f, i) => (
                              <li key={i} className="flex gap-2.5 text-sm">
                                <span className={`mt-1.5 h-2 w-2 rounded-full shrink-0 ${theme.accentSolid}`} />
                                <div className="text-gray-300 text-sm">{f.text}</div>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                      {insights.report.recommendations.length > 0 && (
                        <div>
                          <h4 className="text-xs uppercase tracking-wide text-gray-500 mb-2">Next Actions</h4>
                          <ol className="space-y-2">
                            {insights.report.recommendations.map((r, i) => (
                              <li key={i} className="flex gap-2.5 text-sm">
                                <span className={`${theme.accentClass} font-semibold`}>{i + 1}.</span>
                                <div>
                                  <span className="text-gray-100">{r.action}</span>
                                  <div className="mt-1">
                                    <button
                                      onClick={() => {
                                        handOffDraft(
                                          `Help me apply this strength coaching recommendation to my HEVY routines: ${r.action}`,
                                        );
                                        navigate("chat");
                                      }}
                                      className="text-xs text-gray-400 hover:text-gray-200 underline"
                                    >
                                      Apply with coach →
                                    </button>
                                  </div>
                                </div>
                              </li>
                            ))}
                          </ol>
                        </div>
                      )}
                    </div>
                  )}
                </section>
              </div>
            )}

            {/* MUSCLE VOLUME */}
            {activeTab === "muscles" && (
              <div className="space-y-4">
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <div className="flex gap-2 text-xs">
                    <button
                      onClick={() => setIncludeSecondary(true)}
                      className={`px-3 py-1.5 rounded-lg border ${
                        includeSecondary
                          ? `${theme.accentBg} ${theme.accentClass} ${theme.accentBorder}`
                          : "border-gray-800 text-gray-400"
                      }`}
                    >
                      Primary (1.0) + Secondary (0.5)
                    </button>
                    <button
                      onClick={() => setIncludeSecondary(false)}
                      className={`px-3 py-1.5 rounded-lg border ${
                        !includeSecondary
                          ? `${theme.accentBg} ${theme.accentClass} ${theme.accentBorder}`
                          : "border-gray-800 text-gray-400"
                      }`}
                    >
                      Primary Muscle Only
                    </button>
                  </div>
                  <div className="flex gap-3 text-xs text-gray-400">
                    {data.state.balance.push_pull_ratio != null && (
                      <span>
                        Push / Pull: <b className="text-gray-200">{data.state.balance.push_pull_ratio}:1</b>
                      </span>
                    )}
                    {data.state.balance.quad_posterior_ratio != null && (
                      <span>
                        Quad / Posterior: <b className="text-gray-200">{data.state.balance.quad_posterior_ratio}:1</b>
                      </span>
                    )}
                  </div>
                </div>

                {data.muscle_group_sets.weeks.length > 0 ? (
                  <StackedBarCard
                    title="Weekly Hard Sets by Muscle Group"
                    subtitle="Warm-up sets excluded · target 10–20 sets/wk per primary muscle for hypertrophy"
                    data={data.muscle_group_sets.weeks}
                    xKey="week"
                    categories={muscleCategories}
                    yLabel="Sets"
                    height={320}
                  />
                ) : (
                  <EmptyState>
                    No muscle-group data yet. Refresh HEVY exercise templates in Settings.
                  </EmptyState>
                )}

                <section className="rounded-xl border border-gray-800 bg-gray-900 p-4 space-y-2.5">
                  <h3 className="text-sm font-semibold text-gray-100">4-Week Average Sets / Week</h3>
                  <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2">
                    {Object.entries(data.state.muscle_sets_4w_avg).map(([m, v]) => (
                      <div key={m} className="rounded-lg bg-gray-800/60 px-3 py-2 flex items-center justify-between">
                        <span className="text-xs text-gray-300">{fmtMuscle(m)}</span>
                        <span className="text-sm font-semibold text-gray-100 tabular-nums">{v}</span>
                      </div>
                    ))}
                  </div>
                </section>
              </div>
            )}

            {/* LIFT PROGRESSION */}
            {activeTab === "lifts" && (
              <div className="grid grid-cols-1 lg:grid-cols-[260px_1fr] gap-4">
                <div className="rounded-xl border border-gray-800 bg-gray-900 p-3 flex flex-col gap-2 max-h-[480px]">
                  <input
                    type="text"
                    value={exerciseSearch}
                    onChange={(e) => setExerciseSearch(e.target.value)}
                    placeholder="Filter exercises…"
                    className="rounded-lg bg-gray-950 border border-gray-700 px-3 py-1.5 text-xs text-gray-100"
                  />
                  <div className="flex-1 overflow-y-auto space-y-1">
                    {filteredExercises.map((ex) => (
                      <button
                        key={ex.key}
                        onClick={() => setSelectedExerciseKey(ex.key)}
                        className={`w-full text-left px-2.5 py-2 rounded-lg text-xs transition-colors ${
                          selectedExerciseKey === ex.key
                            ? `${theme.accentBg} ${theme.accentClass} font-medium`
                            : "text-gray-300 hover:bg-gray-800"
                        }`}
                      >
                        <div className="truncate">{ex.title}</div>
                        <div className="text-[10px] text-gray-500">
                          {ex.sessions} session{ex.sessions === 1 ? "" : "s"}
                          {ex.primary_muscle_group ? ` · ${fmtMuscle(ex.primary_muscle_group)}` : ""}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="space-y-4 min-w-0">
                  {selectedExerciseObj && exerciseChartData.length > 0 ? (
                    <TimeSeriesLineCard
                      title={`${selectedExerciseObj.title} Progression`}
                      subtitle={`Estimated 1RM and top working-set weight (${massLabel})`}
                      data={exerciseChartData}
                      xKey="date"
                      series={[
                        { key: "e1rm", label: `Est. 1RM (${massLabel})`, color: "#fb923c", strokeWidth: 2, connectNulls: true },
                        { key: "top_weight", label: `Top Weight (${massLabel})`, color: "#60a5fa", dashed: true, connectNulls: true },
                      ]}
                      height={320}
                    />
                  ) : (
                    <EmptyState>Select an exercise to view strength progression.</EmptyState>
                  )}
                </div>
              </div>
            )}

            {/* VOLUME & EFFORT */}
            {activeTab === "volume" && (
              <div className="space-y-4">
                <WeeklyBarCard
                  title={`Weekly Volume (${massLabel})`}
                  data={volumeSeries}
                  unitLabel={` ${massLabel}`}
                  valueLabel="Volume"
                  barColor="#fb923c"
                  formatValue={(v) => `${Math.round(v).toLocaleString()} ${massLabel}`}
                />
                <WeeklyBarCard
                  title="Weekly Sessions"
                  data={data.weekly_sessions}
                  unitLabel=""
                  valueLabel="Sessions"
                  barColor="#60a5fa"
                  formatValue={(v) => `${Math.round(v)} sessions`}
                />
                {data.rpe_trend.length > 0 && (
                  <TimeSeriesLineCard
                    title="Session RPE Trend"
                    subtitle="Session RPE (or average working-set RPE) with 5-session rolling average"
                    data={data.rpe_trend}
                    xKey="date"
                    yAxes={[{ id: "rpe", domain: [5, 10] }]}
                    series={[
                      { key: "rpe", label: "Session RPE", color: "#94a3b8", strokeWidth: 1.5 },
                      { key: "rolling_avg", label: "5-session avg", color: "#fb923c", strokeWidth: 2.2 },
                    ]}
                  />
                )}
              </div>
            )}

            {/* PERSONAL RECORDS */}
            {activeTab === "records" && (
              <section className="rounded-xl border border-gray-800 bg-gray-900 overflow-hidden">
                {data.records.length === 0 ? (
                  <div className="p-6">
                    <EmptyState>
                      Personal records unlock after at least 4 workouts spanning 14+ days.
                    </EmptyState>
                  </div>
                ) : (
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-left text-xs text-gray-500 border-b border-gray-800">
                        <th className="px-4 py-3 font-medium">Lift / Metric</th>
                        <th className="px-4 py-3 font-medium">Record</th>
                        <th className="px-4 py-3 font-medium">Previous</th>
                        <th className="px-4 py-3 font-medium">Date</th>
                        <th className="px-4 py-3 font-medium text-right">Session</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-800/70">
                      {data.records.map((r) => (
                        <tr key={r.id} className="hover:bg-gray-800/40">
                          <td className="px-4 py-3 font-medium text-gray-100">
                            {r.label}
                            {r.is_new && (
                              <span className="ml-2">
                                <Badge tone="highlight">New PR</Badge>
                              </span>
                            )}
                          </td>
                          <td className={`px-4 py-3 font-semibold tabular-nums ${theme.accentClass}`}>
                            {r.formatted}
                          </td>
                          <td className="px-4 py-3 text-xs text-gray-500 tabular-nums">
                            {r.previous?.formatted ?? "—"}
                          </td>
                          <td className="px-4 py-3 text-xs text-gray-400">
                            {formatDate(r.date, "short")}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <a
                              href={hrefFor("workouts", r.workout_id)}
                              className="text-xs text-gray-400 hover:text-gray-100 underline"
                            >
                              View workout →
                            </a>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </section>
            )}
          </>
        )}
      </div>
    </div>
  );
}
