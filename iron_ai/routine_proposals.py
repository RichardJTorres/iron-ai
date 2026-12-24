"""Validation and diff generation for coach-proposed HEVY routine changes.

The coach calls ``propose_routine_change`` to suggest creating a new HEVY routine or
updating an existing one. Nothing is pushed to HEVY during the chat turn: we validate the
proposal (including every ``exercise_template_id``), normalize weights to kg, compute a
human-readable diff against the current routine, and surface a structured proposal object
for the chat UI's "Approve & Push to Hevy" card.
"""

from typing import Any

from .hevy_sync import build_hevy_routine_payload
from .units import DEFAULT_UNIT_SYSTEM, Quantity, UnitSystem, format_value, to_si

WEIGHT_UNITS = {"kg": UnitSystem.METRIC, "lbs": UnitSystem.IMPERIAL, "lb": UnitSystem.IMPERIAL}


def _normalize_sets(raw_sets: list[dict[str, Any]], weight_unit: str) -> list[dict[str, Any]]:
    unit_sys = WEIGHT_UNITS.get(weight_unit.lower(), UnitSystem.METRIC)
    out: list[dict[str, Any]] = []
    for s in raw_sets:
        if not isinstance(s, dict):
            raise ValueError("Each set must be an object")
        weight_kg = s.get("weight_kg")
        if weight_kg is None and s.get("weight") is not None:
            try:
                w = float(s["weight"])
            except (TypeError, ValueError):
                raise ValueError(f"Set weight must be a number, got {s['weight']!r}") from None
            weight_kg = round(to_si(w, Quantity.MASS, unit_sys), 2)
        elif weight_kg is not None:
            try:
                weight_kg = round(float(weight_kg), 2)
            except (TypeError, ValueError):
                raise ValueError(f"weight_kg must be a number, got {weight_kg!r}") from None

        rep_range = s.get("rep_range") if isinstance(s.get("rep_range"), dict) else {}
        rep_start = (
            s["rep_range_start"] if s.get("rep_range_start") is not None else rep_range.get("start")
        )
        rep_end = s["rep_range_end"] if s.get("rep_range_end") is not None else rep_range.get("end")
        set_type = str(s.get("set_type") or s.get("type") or "normal").strip().lower()
        out.append(
            {
                "set_type": set_type,
                "weight_kg": weight_kg,
                "reps": int(s["reps"]) if s.get("reps") is not None else None,
                "rep_range_start": int(rep_start) if rep_start is not None else None,
                "rep_range_end": int(rep_end) if rep_end is not None else None,
                "duration_s": (
                    int(s["duration_s"])
                    if s.get("duration_s") is not None
                    else (
                        int(s["duration_seconds"])
                        if s.get("duration_seconds") is not None
                        else None
                    )
                ),
                "distance_m": (
                    float(s["distance_m"])
                    if s.get("distance_m") is not None
                    else (
                        float(s["distance_meters"])
                        if s.get("distance_meters") is not None
                        else None
                    )
                ),
            }
        )
    return out


def _describe_exercise_sets(ex: dict[str, Any], units: UnitSystem) -> str:
    sets = ex.get("sets") or []
    working = [s for s in sets if s.get("set_type") != "warmup"]
    warmups = len(sets) - len(working)
    rep_bits = []
    for s in working:
        if s.get("rep_range_start") is not None and s.get("rep_range_end") is not None:
            rep_bits.append(f"{s['rep_range_start']}-{s['rep_range_end']}")
        elif s.get("reps") is not None:
            rep_bits.append(str(s["reps"]))
    rep_str = rep_bits[0] if rep_bits and len(set(rep_bits)) == 1 else (",".join(rep_bits) or "—")
    weights = [s["weight_kg"] for s in working if s.get("weight_kg") is not None]
    w_str = f" @ {format_value(max(weights), Quantity.MASS, units, decimals=1)}" if weights else ""
    wu_str = f" (+{warmups} warmup)" if warmups else ""
    return f"{len(working)}×{rep_str}{w_str}{wu_str}"


def build_routine_proposal(
    args: dict[str, Any],
    existing_routine: dict[str, Any] | None,
    template_map: dict[str, dict[str, Any]],
    units: UnitSystem = DEFAULT_UNIT_SYSTEM,
) -> dict[str, Any]:
    """Validate ``propose_routine_change`` args and build a structured proposal with diff.

    Raises ``ValueError`` with an actionable message if validation fails.
    """
    if not isinstance(args, dict):
        raise ValueError("Proposal arguments must be an object")

    action = str(args.get("action") or "").strip().lower()
    if action not in ("create", "update"):
        raise ValueError("action must be 'create' or 'update'")

    routine_id = str(args.get("routine_id") or "").strip() or None
    if action == "update":
        if not routine_id:
            raise ValueError("routine_id is required when action is 'update'")
        if existing_routine is None:
            raise ValueError(
                f"No cached routine found with id {routine_id!r}. Call get_routines to see current routine ids."
            )

    weight_unit = str(args.get("weight_unit") or ("lbs" if units == UnitSystem.IMPERIAL else "kg"))
    if weight_unit.lower() not in WEIGHT_UNITS:
        raise ValueError(f"weight_unit must be 'kg' or 'lbs', got {weight_unit!r}")

    raw_exercises = args.get("exercises")
    if not isinstance(raw_exercises, list) or not raw_exercises:
        raise ValueError("exercises must be a non-empty list")

    normalized_exercises: list[dict[str, Any]] = []
    for idx, ex in enumerate(raw_exercises, start=1):
        if not isinstance(ex, dict):
            raise ValueError(f"Exercise {idx} must be an object")
        tid = str(ex.get("exercise_template_id") or "").strip()
        tpl = template_map.get(tid)
        if not tid or tpl is None:
            raise ValueError(
                f"Exercise {idx}: unknown exercise_template_id {tid!r}. "
                "Call search_exercise_templates first to look up valid HEVY template ids."
            )
        raw_sets = ex.get("sets")
        if not isinstance(raw_sets, list) or not raw_sets:
            raise ValueError(f"Exercise {idx} ({tpl['title']}): must include at least one set")
        normalized_exercises.append(
            {
                "exercise_template_id": tid,
                "title": tpl["title"],
                "primary_muscle_group": tpl.get("primary_muscle_group"),
                "superset_id": ex.get("superset_id"),
                "rest_seconds": (
                    int(ex["rest_seconds"]) if ex.get("rest_seconds") is not None else None
                ),
                "notes": (ex.get("notes") or "").strip() or None,
                "sets": _normalize_sets(raw_sets, weight_unit),
            }
        )

    title = (args.get("title") or "").strip()
    if not title and existing_routine:
        title = existing_routine.get("title") or ""
    if not title:
        raise ValueError("title is required")

    raw_folder = args.get("folder_id") if action == "create" else None
    folder_id = (
        str(raw_folder).strip() if raw_folder is not None and str(raw_folder).strip() else None
    )
    spec = {
        "title": title,
        "folder_id": folder_id,
        "notes": (args.get("notes") or "").strip(),
        "exercises": normalized_exercises,
    }
    # Validate against the exact HEVY v1 payload builder
    build_hevy_routine_payload(spec, template_map, include_folder=(action == "create"))

    # Compute diff summary
    before_exercises = (existing_routine or {}).get("exercises") or []
    before_by_tid = {e.get("exercise_template_id"): e for e in before_exercises}
    after_by_tid = {e.get("exercise_template_id"): e for e in normalized_exercises}

    added = [
        f"{e['title']} ({_describe_exercise_sets(e, units)})"
        for e in normalized_exercises
        if e["exercise_template_id"] not in before_by_tid
    ]
    removed = [
        e.get("title") or e.get("exercise_template_id")
        for e in before_exercises
        if e.get("exercise_template_id") not in after_by_tid
    ]
    modified = []
    for e in normalized_exercises:
        prev = before_by_tid.get(e["exercise_template_id"])
        if prev is not None:
            before_desc = _describe_exercise_sets(prev, units)
            after_desc = _describe_exercise_sets(e, units)
            if before_desc != after_desc or (prev.get("rest_seconds") != e.get("rest_seconds")):
                modified.append(f"{e['title']}: {before_desc} → {after_desc}")

    sets_before = sum(
        sum(1 for s in e.get("sets") or [] if s.get("set_type") != "warmup")
        for e in before_exercises
    )
    sets_after = sum(
        sum(1 for s in e.get("sets") or [] if s.get("set_type") != "warmup")
        for e in normalized_exercises
    )

    rationale = (args.get("rationale") or "").strip()
    return {
        "action": action,
        "routine_id": routine_id,
        "title": title,
        "folder_id": spec["folder_id"],
        "notes": spec["notes"],
        "rationale": rationale,
        "exercises": normalized_exercises,
        "diff": {
            "added_exercises": added,
            "removed_exercises": removed,
            "modified_exercises": modified,
            "working_sets_before": sets_before if action == "update" else 0,
            "working_sets_after": sets_after,
            "exercise_count_before": len(before_exercises) if action == "update" else 0,
            "exercise_count_after": len(normalized_exercises),
        },
    }
