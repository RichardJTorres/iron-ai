"""Deterministic Strength Training State: muscle-group hard sets, lift trends, fatigue flags.

Pure: no DB access, takes ``today: date`` explicitly. Read by the Coach system prompt, Insights
digest, Today dashboard, and Analytics UI so every surface reports the exact same numbers.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from ..dates import fmt_day
from ..units import DEFAULT_UNIT_SYSTEM, Quantity, UnitSystem, format_value
from .analytics import (
    POSTERIOR_MUSCLES,
    PULL_MUSCLES,
    PUSH_MUSCLES,
    QUAD_MUSCLES,
    SECONDARY_SET_CREDIT,
    _normalize_muscle,
    _parse_date,
    compute_exercise_progression,
    format_muscle_label,
    list_trained_exercises,
    monday_of,
)

RECENT_WEEKS = 4
PRIOR_WEEKS = 8
HIGH_RPE_THRESHOLD = 8.7
HIGH_RPE_STREAK_WEEKS = 3
IMBALANCE_RATIO_THRESHOLD = 1.65
MIN_GROUP_SETS_FOR_RATIO = 8.0


@dataclass
class StrengthTrainingState:
    as_of: str
    recent_4w: dict[str, Any] = field(default_factory=dict)
    prior_8w: dict[str, Any] = field(default_factory=dict)
    weekly_series: list[dict[str, Any]] = field(default_factory=list)
    muscle_sets_4w_avg: dict[str, float] = field(default_factory=dict)
    balance: dict[str, Any] = field(default_factory=dict)
    tracked_lifts: list[dict[str, Any]] = field(default_factory=list)
    flags: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of,
            "recent_4w": self.recent_4w,
            "prior_8w": self.prior_8w,
            "weekly_series": self.weekly_series,
            "muscle_sets_4w_avg": self.muscle_sets_4w_avg,
            "balance": self.balance,
            "tracked_lifts": self.tracked_lifts,
            "flags": self.flags,
        }


def _workout_rpe(w: dict[str, Any]) -> float | None:
    val = w.get("perceived_exertion")
    if val is None:
        val = w.get("avg_rpe")
    return float(val) if val is not None else None


def build_strength_state(
    workouts: list[dict[str, Any]],
    today: date,
    readiness: list[dict[str, Any]] | None = None,
) -> StrengthTrainingState:
    """Compute the deterministic Strength Training State as of ``today``."""
    this_monday = monday_of(today)
    # 12 completed weeks + current in-progress week
    start_monday = this_monday - timedelta(weeks=RECENT_WEEKS + PRIOR_WEEKS)
    dated = [(d, w) for w in workouts if (d := _parse_date(w)) is not None and d <= today]

    by_week: dict[date, list[dict]] = defaultdict(list)
    muscle_by_week: dict[date, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for d, w in dated:
        wk = monday_of(d)
        by_week[wk].append(w)
        for ex in w.get("exercises") or []:
            working = sum(1 for s in ex.get("sets") or [] if s.get("set_type") != "warmup")
            if working <= 0:
                continue
            p = _normalize_muscle(ex.get("primary_muscle_group"))
            muscle_by_week[wk][p] += working
            for sec in ex.get("secondary_muscle_groups") or []:
                s_key = _normalize_muscle(sec)
                if s_key and s_key != p:
                    muscle_by_week[wk][s_key] += working * SECONDARY_SET_CREDIT

    weekly_series: list[dict[str, Any]] = []
    for offset in range(RECENT_WEEKS + PRIOR_WEEKS, -1, -1):
        wk = this_monday - timedelta(weeks=offset)
        acts = by_week.get(wk, [])
        rpes = [r for a in acts if (r := _workout_rpe(a)) is not None]
        weekly_series.append(
            {
                "week_start": wk.isoformat(),
                "sessions": len(acts),
                "working_sets": sum(int(a.get("total_working_sets") or 0) for a in acts),
                "volume_kg": round(sum(float(a.get("total_volume_kg") or 0.0) for a in acts), 1),
                "avg_rpe": round(sum(rpes) / len(rpes), 2) if rpes else None,
                "is_current": wk == this_monday,
            }
        )

    completed = [w for w in weekly_series if not w["is_current"]]
    recent_slice = completed[-RECENT_WEEKS:]
    prior_slice = completed[-(RECENT_WEEKS + PRIOR_WEEKS) : -RECENT_WEEKS]

    def _window_summary(items: list[dict]) -> dict[str, Any]:
        if not items:
            return {
                "sessions_per_wk": 0.0,
                "sets_per_wk": 0.0,
                "volume_kg_per_wk": 0.0,
                "avg_rpe": None,
            }
        n = len(items)
        rpes = [x["avg_rpe"] for x in items if x["avg_rpe"] is not None]
        return {
            "sessions_per_wk": round(sum(x["sessions"] for x in items) / n, 1),
            "sets_per_wk": round(sum(x["working_sets"] for x in items) / n, 1),
            "volume_kg_per_wk": round(sum(x["volume_kg"] for x in items) / n, 1),
            "avg_rpe": round(sum(rpes) / len(rpes), 2) if rpes else None,
        }

    recent_4w = _window_summary(recent_slice)
    prior_8w = _window_summary(prior_slice)

    # 4-week average weekly hard sets per muscle group (completed weeks)
    recent_mondays = [date.fromisoformat(x["week_start"]) for x in recent_slice]
    muscle_totals: dict[str, float] = defaultdict(float)
    for wk in recent_mondays:
        for m, cnt in muscle_by_week.get(wk, {}).items():
            muscle_totals[m] += cnt
    muscle_sets_4w_avg = {
        m: round(cnt / max(1, len(recent_mondays)), 1)
        for m, cnt in sorted(muscle_totals.items(), key=lambda kv: -kv[1])
        if cnt > 0
    }

    # Movement balance ratios (4-week avg sets/week)
    push_sets = round(sum(v for k, v in muscle_sets_4w_avg.items() if k in PUSH_MUSCLES), 1)
    pull_sets = round(sum(v for k, v in muscle_sets_4w_avg.items() if k in PULL_MUSCLES), 1)
    quad_sets = round(sum(v for k, v in muscle_sets_4w_avg.items() if k in QUAD_MUSCLES), 1)
    post_sets = round(sum(v for k, v in muscle_sets_4w_avg.items() if k in POSTERIOR_MUSCLES), 1)
    balance = {
        "push_sets_per_wk": push_sets,
        "pull_sets_per_wk": pull_sets,
        "push_pull_ratio": round(push_sets / pull_sets, 2) if pull_sets > 0 else None,
        "quad_sets_per_wk": quad_sets,
        "posterior_sets_per_wk": post_sets,
        "quad_posterior_ratio": round(quad_sets / post_sets, 2) if post_sets > 0 else None,
    }

    # Top tracked weighted lifts (up to 6 most-trained weighted exercises)
    trained = [e for e in list_trained_exercises(workouts) if e.get("best_e1rm_kg") is not None]
    cutoff_30 = (today - timedelta(days=30)).isoformat()
    cutoff_90 = (today - timedelta(days=90)).isoformat()
    tracked_lifts: list[dict[str, Any]] = []
    for ex in trained[:6]:
        prog = compute_exercise_progression(workouts, ex["key"])
        pts = [
            p
            for p in prog["points"]
            if p.get("best_e1rm_kg") is not None and p["date"] <= today.isoformat()
        ]
        if not pts:
            continue
        all_time = max(p["best_e1rm_kg"] for p in pts)
        d30 = [p["best_e1rm_kg"] for p in pts if p["date"] >= cutoff_30]
        d90_prior = [p["best_e1rm_kg"] for p in pts if cutoff_90 <= p["date"] < cutoff_30]
        best_30 = max(d30) if d30 else None
        best_prior = max(d90_prior) if d90_prior else None
        delta_pct = (
            round(100.0 * (best_30 - best_prior) / best_prior, 1)
            if best_30 is not None and best_prior and best_prior > 0
            else None
        )
        tracked_lifts.append(
            {
                "title": ex["title"],
                "primary_muscle_group": ex.get("primary_muscle_group"),
                "sessions": ex["sessions"],
                "best_30d_e1rm_kg": best_30,
                "best_all_time_e1rm_kg": all_time,
                "delta_vs_prior_60d_pct": delta_pct,
                "last_date": pts[-1]["date"],
            }
        )

    # Advisory fatigue / deload / balance flags
    flags: list[dict[str, Any]] = []
    # 1. Consecutive high-RPE weeks
    high_rpe_streak = 0
    for wk_row in reversed(completed):
        if wk_row["avg_rpe"] is not None and wk_row["avg_rpe"] >= HIGH_RPE_THRESHOLD:
            high_rpe_streak += 1
        elif wk_row["sessions"] > 0:
            break
    if high_rpe_streak >= HIGH_RPE_STREAK_WEEKS:
        flags.append(
            {
                "kind": "high_rpe_streak",
                "severity": "warning",
                "text": (
                    f"{high_rpe_streak} consecutive weeks with avg RPE >= {HIGH_RPE_THRESHOLD:g} — "
                    "fatigue may be accumulating; consider a deload if reps/e1RM are stalling."
                ),
            }
        )

    # 2. Sharp set-volume spike (>35% above 8-week prior avg, and >= +15 sets/week)
    if (
        prior_8w["sets_per_wk"] >= 15
        and recent_4w["sets_per_wk"] - prior_8w["sets_per_wk"] >= 15
        and recent_4w["sets_per_wk"] / prior_8w["sets_per_wk"] >= 1.35
    ):
        pct = round(
            100.0 * (recent_4w["sets_per_wk"] - prior_8w["sets_per_wk"]) / prior_8w["sets_per_wk"]
        )
        flags.append(
            {
                "kind": "volume_spike",
                "severity": "info",
                "text": (
                    f"4-week working-set volume ({recent_4w['sets_per_wk']:g} sets/wk) is +{pct}% "
                    f"above the prior 8-week average ({prior_8w['sets_per_wk']:g} sets/wk)."
                ),
            }
        )

    # 3. Push/pull imbalance over 4-week block
    ratio = balance["push_pull_ratio"]
    if (
        ratio is not None
        and push_sets + pull_sets >= MIN_GROUP_SETS_FOR_RATIO
        and (ratio >= IMBALANCE_RATIO_THRESHOLD or ratio <= 1 / IMBALANCE_RATIO_THRESHOLD)
    ):
        heavier = "push" if ratio > 1 else "pull"
        flags.append(
            {
                "kind": "muscle_imbalance",
                "severity": "info",
                "text": (
                    f"4-week push:pull set balance leans {heavier} "
                    f"({push_sets:g} push vs {pull_sets:g} pull sets/wk, ratio {ratio:.2f})."
                ),
            }
        )

    # 4. Recent readiness alerts (last 3 days)
    if readiness:
        recent_cutoff = (today - timedelta(days=2)).isoformat()
        recent_r = [r for r in readiness if (r.get("date") or "") >= recent_cutoff]
        if any(r.get("illness") for r in recent_r):
            flags.append(
                {
                    "kind": "readiness_illness",
                    "severity": "warning",
                    "text": "Athlete logged illness in Daily Readiness within the last 3 days.",
                }
            )
        if any(r.get("niggle") for r in recent_r):
            flags.append(
                {
                    "kind": "readiness_niggle",
                    "severity": "warning",
                    "text": "Athlete flagged a pain/niggle in Daily Readiness within the last 3 days.",
                }
            )

    return StrengthTrainingState(
        as_of=today.isoformat(),
        recent_4w=recent_4w,
        prior_8w=prior_8w,
        weekly_series=weekly_series,
        muscle_sets_4w_avg=muscle_sets_4w_avg,
        balance=balance,
        tracked_lifts=tracked_lifts,
        flags=flags,
    )


def render_for_prompt(state: StrengthTrainingState, units: UnitSystem = DEFAULT_UNIT_SYSTEM) -> str:
    """Render deterministic Strength Training State for the coach system prompt."""
    r4, p8 = state.recent_4w, state.prior_8w
    if (
        r4.get("sessions_per_wk", 0) == 0
        and p8.get("sessions_per_wk", 0) == 0
        and not state.tracked_lifts
    ):
        return ""

    def mass(kg: float | None, dec: int = 0) -> str:
        return format_value(kg, Quantity.MASS, units, decimals=dec) if kg is not None else "—"

    lines = [
        f"## Strength Training State (as of {fmt_day(state.as_of)})",
        f"- Last 4 full weeks avg: {r4['sessions_per_wk']:g} sessions/wk, "
        f"{r4['sets_per_wk']:g} working sets/wk, {mass(r4['volume_kg_per_wk'])}/wk"
        + (f", avg RPE {r4['avg_rpe']:g}" if r4.get("avg_rpe") is not None else ""),
    ]
    if p8.get("sessions_per_wk", 0) > 0:
        lines.append(
            f"- Prior 8 full weeks avg: {p8['sessions_per_wk']:g} sessions/wk, "
            f"{p8['sets_per_wk']:g} working sets/wk, {mass(p8['volume_kg_per_wk'])}/wk"
            + (f", avg RPE {p8['avg_rpe']:g}" if p8.get("avg_rpe") is not None else "")
        )

    if state.muscle_sets_4w_avg:
        muscles_str = ", ".join(
            f"{format_muscle_label(m)} {v:g}"
            for m, v in list(state.muscle_sets_4w_avg.items())[:10]
        )
        lines.append(
            f"- Weekly hard sets by muscle (4w avg; primary=1.0, secondary=0.5): {muscles_str}"
        )

    b = state.balance
    if b.get("push_pull_ratio") is not None:
        lines.append(
            f"- Balance (4w avg): Push {b['push_sets_per_wk']:g} vs Pull {b['pull_sets_per_wk']:g} sets/wk "
            f"(ratio {b['push_pull_ratio']:.2f})"
            + (
                f" | Quads {b['quad_sets_per_wk']:g} vs Posterior {b['posterior_sets_per_wk']:g} sets/wk"
                if b.get("quad_sets_per_wk") or b.get("posterior_sets_per_wk")
                else ""
            )
        )

    if state.tracked_lifts:
        lines.append("- Key lifts (estimated 1RM):")
        for lft in state.tracked_lifts:
            d30 = (
                mass(lft["best_30d_e1rm_kg"], 1)
                if lft["best_30d_e1rm_kg"] is not None
                else "no 30d"
            )
            best = mass(lft["best_all_time_e1rm_kg"], 1)
            delta = (
                f" ({lft['delta_vs_prior_60d_pct']:+.1f}% vs prior 60d)"
                if lft["delta_vs_prior_60d_pct"] is not None
                else ""
            )
            lines.append(f"  - {lft['title']}: 30d best {d30}, all-time {best}{delta}")

    if state.flags:
        lines.append("- Advisory signals:")
        for fl in state.flags:
            lines.append(f"  - ({fl['severity']}) {fl['text']}")

    return "\n".join(lines)
