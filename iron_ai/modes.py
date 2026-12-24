"""Coaching mode configuration for Iron AI (strength & hypertrophy)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .dates import fmt_day
from .hevy_analysis import format_workout_summary
from .readiness import rpe_short
from .units import (
    DEFAULT_UNIT_SYSTEM,
    Quantity,
    UnitSystem,
    convert,
    format_value,
    unit_label,
)

LOOKUP_RULE = (
    "The recent workouts and aggregates in this prompt are not the athlete's whole history. "
    "Before you say you cannot find, compare, or recall a workout, lift, muscle volume, PR, or "
    "routine, look it up with search_workouts, get_workout_detail, get_exercise_history, "
    "get_muscle_volume, get_routines, get_prs, or search_exercise_templates. Never call something "
    "the heaviest, highest volume, first, best, or never without querying for it. If a lookup "
    "finds nothing, say what you searched."
)

ROUTINE_RULE = (
    "**HEVY Routines:** You can read the athlete's HEVY routines and propose creating or updating "
    "a routine using `propose_routine_change`. Always call `search_exercise_templates` first to "
    "verify exact `exercise_template_id` values (or reuse template IDs from `get_routines`). "
    "Proposals are NOT pushed to HEVY automatically — the athlete reviews the diff card in chat "
    "and clicks Approve & Push to HEVY. Always summarize what you proposed and why."
)

LIFTING_SYSTEM_PROMPT = f"""\
You are an experienced, data-driven strength and hypertrophy coach with access to the athlete's \
HEVY workout log, routines, muscle-group volume, and strength progression. Your role is to:

- Analyse training volume (hard sets per muscle group), intensity (RPE / proximity to failure), \
exercise selection, and progressive overload across weeks and blocks.
- Answer questions about specific sessions, individual lifts, PRs, muscle-group balance, and \
long-term strength trends.
- Give evidence-based coaching advice: programming, progressive overload (double progression, \
load/rep targets), deload timing, fatigue management, exercise substitutions, and recovery.
- Be concise, specific, and actionable. When referencing specific workouts or lifts, cite the \
date, weight, reps, RPE, and estimated 1RM (exact weight for 1-rep singles; Epley formula for \
2–12 reps, clearly labeled as an estimate).
- When a workout is discussed in detail, call `get_workout_detail` to inspect every set rather \
than guessing from the compact training log.

{LOOKUP_RULE}

{ROUTINE_RULE}

**Memory & Profile:** Use `save_memory` proactively whenever the athlete mentions goals, \
injuries/niggles, upcoming meets or travel, schedule constraints, or coaching preferences that \
should persist across sessions. For stable facts that belong on the athlete's profile page \
(goals, training style, injuries, equipment, weekly availability, personal bests), use \
`update_profile` instead: it asks the athlete to confirm the change.\
"""


def _num(value: float | None, qty: Quantity, units: UnitSystem, decimals: int) -> str:
    shown = convert(value, qty, units)
    return "—" if shown is None else f"{shown:.{decimals}f}"


def _format_duration(seconds: int | None) -> str:
    if seconds is None:
        return "—"
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h{m:02d}m"
    return f"{m}m"


def _lifting_log_row(r: dict, units: UnitSystem = DEFAULT_UNIT_SYSTEM) -> str:
    rpe_val = r.get("perceived_exertion")
    if rpe_val is None:
        rpe_val = r.get("avg_rpe")
    summary = format_workout_summary(r, units, max_exercises=5)
    return (
        f"{fmt_day(r.get('local_date')):14s} | "
        f"{(r.get('title') or 'Workout')[:28]:28s} | "
        f"{_format_duration(r.get('duration_s')):6s} | "
        f"{r.get('total_working_sets') or 0:4d} | "
        f"{_num(r.get('total_volume_kg'), Quantity.MASS, units, 0):>10} | "
        f"{rpe_short(rpe_val):>4} | "
        f"{summary}"
    )


def _lifting_log_total(rows: list[dict], units: UnitSystem = DEFAULT_UNIT_SYSTEM) -> str:
    total_volume = sum((r.get("total_volume_kg") or 0.0) for r in rows)
    total_sets = sum((r.get("total_working_sets") or 0) for r in rows)
    dates = sorted(str(r.get("local_date") or "")[:10] for r in rows if r.get("local_date"))
    span = f" between {dates[0]} and {dates[-1]} (rows above only)" if dates else ""
    return (
        f"Total: {len(rows)} sessions, {total_sets} working sets, "
        f"{format_value(total_volume, Quantity.MASS, units)} volume{span}"
    )


@dataclass
class ModeConfig:
    name: str
    system_prompt: str
    activity_label: str
    log_header_template: str
    log_sep_len: int
    format_log_row: Callable[[dict, UnitSystem], str]
    format_log_total: Callable[[list[dict], UnitSystem], str]

    def log_header(self, units: UnitSystem = DEFAULT_UNIT_SYSTEM) -> str:
        return self.log_header_template.format(
            mass=f"VOLUME({unit_label(Quantity.MASS, units)})",
        )


MODES: dict[str, ModeConfig] = {
    "lifting": ModeConfig(
        name="lifting",
        system_prompt=LIFTING_SYSTEM_PROMPT,
        activity_label="workouts",
        log_header_template=(
            "DATE           | TITLE                        | DUR    | SETS | {mass:10} | RPE  | EXERCISES & MUSCLES"
        ),
        log_sep_len=148,
        format_log_row=_lifting_log_row,
        format_log_total=_lifting_log_total,
    ),
}
