"""Builds a single-workout text block for chat attachments.

Used when the athlete attaches a HEVY workout to a chat turn (from the composer's
workout picker or the Workouts page's "Discuss in chat" bridge). Unlike the compact
training log in coach.py, this includes every exercise, set, rep, weight, RPE, e1RM,
notes, readiness, and any cached Deep Dive report.
"""

from typing import Any

from .dates import fmt_day
from .hevy_analysis import format_set_compact
from .readiness import render_day_readiness
from .units import DEFAULT_UNIT_SYSTEM, Quantity, UnitSystem, format_value


def _format_duration(seconds: int | None) -> str | None:
    if seconds is None:
        return None
    h, rem = divmod(int(seconds), 3600)
    m, _ = divmod(rem, 60)
    return f"{h}h{m:02d}m" if h else f"{m}m"


def build_workout_card(
    workout: dict[str, Any],
    units: UnitSystem = DEFAULT_UNIT_SYSTEM,
    readiness: dict | None = None,
    readiness_baselines: dict | None = None,
) -> str:
    """Format one hydrated HEVY workout's complete detail as a text block for chat."""
    title = workout.get("title") or "Untitled Workout"
    local_date = workout.get("local_date") or "unknown date"
    day_str = fmt_day(local_date) if local_date != "unknown date" else local_date

    lines = [f"## Attached Workout: {title} ({day_str}) [id: {workout.get('id', '')}]"]

    stats: list[str] = []
    dur = _format_duration(workout.get("duration_s"))
    if dur:
        stats.append(f"Duration: {dur}")
    if workout.get("total_working_sets") is not None:
        stats.append(f"Working sets: {workout['total_working_sets']}")
    if workout.get("total_volume_kg") is not None:
        stats.append(f"Volume: {format_value(workout['total_volume_kg'], Quantity.MASS, units)}")
    if workout.get("avg_rpe") is not None:
        stats.append(f"Avg set RPE: {workout['avg_rpe']:g}")
    if workout.get("perceived_exertion") is not None:
        stats.append(f"Session RPE: {workout['perceived_exertion']:g}/10")
    lines.append(" | ".join(stats) if stats else "No summary stats recorded.")

    if workout.get("primary_muscles"):
        lines.append("Primary muscles: " + ", ".join(workout["primary_muscles"]))
    if workout.get("description"):
        lines.append(f"HEVY notes: {workout['description'].strip()}")

    exercises = workout.get("exercises") or []
    if exercises:
        lines.append("\n### Exercises & Sets")
        for ex in exercises:
            muscle = ex.get("primary_muscle_group") or ""
            header = f"- **{ex.get('title', 'Exercise')}**"
            if muscle:
                header += f" ({muscle})"
            if ex.get("superset_id") is not None:
                header += f" [Superset {ex['superset_id']}]"
            if ex.get("exercise_template_id"):
                header += f" [template: {ex['exercise_template_id']}]"
            lines.append(header)
            if ex.get("notes"):
                lines.append(f"  Exercise note: {ex['notes'].strip()}")
            for idx, s in enumerate(ex.get("sets") or [], start=1):
                e1rm = (
                    f" (est. 1RM {format_value(s['e1rm_kg'], Quantity.MASS, units, decimals=1)})"
                    if s.get("e1rm_kg")
                    else ""
                )
                lines.append(f"  {idx}. {format_set_compact(s, units)}{e1rm}")
    else:
        lines.append("No exercises recorded in this workout.")

    day_readiness = render_day_readiness(readiness, readiness_baselines)
    if day_readiness:
        lines.append(day_readiness)

    if workout.get("user_notes"):
        lines.append(f"Athlete notes: {workout['user_notes'].strip()}")

    if workout.get("deep_dive_report"):
        lines.append("Deep dive analysis:\n" + workout["deep_dive_report"])
    else:
        lines.append("Deep dive analysis: not yet run for this workout.")

    return "\n".join(lines)


# Backwards-compatible alias for any callers using the old name
build_activity_card = build_workout_card
