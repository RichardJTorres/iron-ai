"""Strength metrics, 1RM estimation, and single-session deep-dive formatting."""

from typing import Any

from .units import DEFAULT_UNIT_SYSTEM, Quantity, UnitSystem, format_value, unit_label

_EPLEY_MAX_REPS = 12


def estimate_1rm(weight_kg: float, reps: int) -> float | None:
    """Estimate 1RM in kg.

    - ``reps == 1`` returns the exact ``weight_kg`` (never inflated by Epley).
    - ``2 <= reps <= 12`` uses Epley: ``weight_kg * (1 + reps / 30)``.
    - Invalid weights or ``reps > 12`` return ``None``.
    """
    if weight_kg <= 0 or reps <= 0 or reps > _EPLEY_MAX_REPS:
        return None
    if reps == 1:
        return round(weight_kg, 1)
    return round(weight_kg * (1 + reps / 30.0), 1)


def format_set_compact(s: dict[str, Any], units: UnitSystem = DEFAULT_UNIT_SYSTEM) -> str:
    """Format one set like ``100.0 kg x 5 @ RPE 8.5`` or ``BW x 12``."""
    w = (
        format_value(s["weight_kg"], Quantity.MASS, units, decimals=1)
        if s.get("weight_kg") is not None
        else "BW"
    )
    if s.get("reps") is not None:
        core = f"{w} × {s['reps']}"
    elif s.get("duration_s") is not None:
        core = f"{w} × {s['duration_s']}s"
    elif s.get("distance_m") is not None:
        core = f"{w} × {round(s['distance_m'])}m"
    else:
        core = w
    bits = []
    if s.get("set_type") and s["set_type"] != "normal":
        bits.append(f"[{s['set_type']}]")
    bits.append(core)
    if s.get("rpe") is not None:
        bits.append(f"RPE {s['rpe']:g}")
    return " ".join(bits)


def format_workout_summary(
    workout: dict[str, Any], units: UnitSystem = DEFAULT_UNIT_SYSTEM, max_exercises: int = 5
) -> str:
    """Deterministic human-readable summary of a hydrated workout in ``units``."""
    ex_parts: list[str] = []
    for ex in workout.get("exercises") or []:
        working = [s for s in ex.get("sets") or [] if s.get("set_type") != "warmup"]
        if not working:
            continue
        # Find the heaviest working set (or highest reps for bodyweight) for accurate display
        top = max(
            working,
            key=lambda s: (float(s.get("weight_kg") or 0.0), int(s.get("reps") or 0)),
        )
        top_w = (
            format_value(top["weight_kg"], Quantity.MASS, units, decimals=1)
            if top.get("weight_kg") is not None
            else "BW"
        )
        reps_vals = [s.get("reps") for s in working if s.get("reps") is not None]
        if reps_vals:
            lo, hi = min(reps_vals), max(reps_vals)
            rep_str = str(lo) if lo == hi else f"{lo}-{hi}"
            ex_parts.append(f"{ex['title']}: {len(working)}×{rep_str} (top {top_w})")
        else:
            ex_parts.append(f"{ex['title']}: {len(working)} sets")

    parts: list[str] = []
    if ex_parts:
        shown = ", ".join(ex_parts[:max_exercises])
        if len(ex_parts) > max_exercises:
            shown += f" (+{len(ex_parts) - max_exercises} more)"
        parts.append(shown)
    if workout.get("primary_muscles"):
        parts.append("muscles: " + ", ".join(workout["primary_muscles"][:4]))
    return " | ".join(parts) if parts else "No working sets logged"


def build_deep_dive_content(
    workout: dict[str, Any], units: UnitSystem = DEFAULT_UNIT_SYSTEM
) -> tuple[str, str]:
    """Return ``(system_prompt, user_content)`` for a single-session strength deep dive."""
    exercises = workout.get("exercises") or []
    if not exercises:
        raise ValueError("No exercise data available for this workout")

    lines = [f"Workout: {workout.get('title') or 'Workout'}  |  Date: {workout.get('local_date')}"]
    if workout.get("duration_s"):
        lines.append(f"Duration: {round(workout['duration_s'] / 60)} min")
    lines.append(
        f"Working sets: {workout.get('total_working_sets', 0)}  |  "
        f"Total volume: {format_value(workout.get('total_volume_kg', 0), Quantity.MASS, units)}"
    )
    if workout.get("avg_rpe") is not None:
        lines.append(f"Avg set RPE: {workout['avg_rpe']:g}")
    if workout.get("description"):
        lines.append(f"HEVY workout notes: {workout['description'].strip()}")
    lines.append("")

    for ex in exercises:
        muscle = ex.get("primary_muscle_group") or ""
        header = f"### {ex.get('title', 'Exercise')}" + (f" ({muscle})" if muscle else "")
        if ex.get("superset_id") is not None:
            header += f" [Superset {ex['superset_id']}]"
        lines.append(header)
        if ex.get("notes"):
            lines.append(f"  Note: {ex['notes'].strip()}")
        for s in ex.get("sets") or []:
            e1rm = (
                f"  (est. 1RM {format_value(s['e1rm_kg'], Quantity.MASS, units, decimals=1)})"
                if s.get("e1rm_kg")
                else ""
            )
            lines.append(f"  - {format_set_compact(s, units)}{e1rm}")
        lines.append("")

    if workout.get("perceived_exertion") is not None:
        lines.append(f"Session RPE: {workout['perceived_exertion']:g}/10")
    if workout.get("user_notes") and workout["user_notes"].strip():
        lines.append(f"Athlete notes: {workout['user_notes'].strip()}")

    return lifting_deep_dive_system_prompt(units), "\n".join(lines)


_DEEP_DIVE_PROMPT = """\
You are an experienced strength and conditioning coach performing a detailed analysis of a single lifting session.

The workout data below lists each exercise with its muscle group, sets, set type (normal/warmup/dropset/failure), weight ({mass_unit}), reps, RPE (6–10 scale), and estimated 1RM where recorded.

Do not ask follow-up questions. Analyse only the data provided and write your report now.

Cover each of these dimensions:
1. **Volume & Effort**: Was total working-set volume and average RPE appropriate? Note any sets pushed to failure or high RPE.
2. **Exercise Selection & Sequencing**: Does the order make sense (heavy compounds first, isolation/accessories after; balanced muscle coverage)?
3. **Set Quality & Fatigue**: Did reps or load drop sharply across sets (suggesting short rest or accumulated fatigue), or were there warm-up/working-set outliers?
4. **Strength Benchmarks**: Highlight top sets and estimated 1RMs for key compound lifts.
5. **Next-Session Adjustments**: End with 3–5 specific, concrete adjustments (load progression, rep targets, exercise swaps, or rest) for the next time the athlete runs this session.

Write all weights in {mass_unit}.\
"""


def lifting_deep_dive_system_prompt(units: UnitSystem = DEFAULT_UNIT_SYSTEM) -> str:
    return _DEEP_DIVE_PROMPT.format(mass_unit=unit_label(Quantity.MASS, units))
