"""Read-only strength lookup tools for the chat coach.

All 7 tools are specified once here (`READ_TOOLS`) and rendered into each LLM provider's
schema by the backend modules. `run_read_tool` executes one deterministically and returns
bounded text for the model; argument errors are returned as `Error: ...`, never raised.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Callable

from .coach import build_training_log
from .dates import fmt_day, parse_day
from .hevy_analysis import format_set_compact
from .lifting.analytics import (
    SECONDARY_SET_CREDIT,
    _normalize_muscle,
    compute_exercise_progression,
    compute_personal_records,
    format_muscle_label,
    monday_of,
)
from .units import Quantity, UnitSystem, format_value

MAX_WORKOUT_ROWS = 20
DEFAULT_WORKOUT_ROWS = 12
MAX_EXERCISE_SESSIONS = 30
DEFAULT_EXERCISE_SESSIONS = 15
MAX_WEEKS = 26
DEFAULT_WEEKS = 12
MAX_TEMPLATES = 25

SORTS = {
    "date": ("local_date", "most recent first"),
    "volume": ("total_volume_kg", "highest volume first"),
    "sets": ("total_working_sets", "most working sets first"),
    "duration": ("duration_s", "longest duration first"),
}


@dataclass(frozen=True)
class ReadTool:
    name: str
    description: str
    parameters: dict


READ_TOOLS = (
    ReadTool(
        "search_workouts",
        "Search the athlete's entire HEVY workout history by date range, title, exercise name, "
        "or muscle group. Use before claiming any superlative (heaviest, highest volume, first, "
        "never) or recalling workouts older than the prompt's recent log. Returns up to 20 rows "
        "with workout IDs you can pass to get_workout_detail.",
        {
            "type": "object",
            "properties": {
                "date_from": {"type": "string", "description": "Inclusive, YYYY-MM-DD."},
                "date_to": {"type": "string", "description": "Inclusive, YYYY-MM-DD."},
                "title_contains": {
                    "type": "string",
                    "description": "Case-insensitive text in the workout title.",
                },
                "exercise_name": {
                    "type": "string",
                    "description": "Case-insensitive match against any exercise title in the workout.",
                },
                "muscle_group": {
                    "type": "string",
                    "description": "Muscle group filter (e.g. chest, quadriceps, lats, shoulders).",
                },
                "sort_by": {
                    "type": "string",
                    "enum": list(SORTS),
                    "description": "Default date. Every sort is highest/newest first.",
                },
                "limit": {
                    "type": "integer",
                    "description": f"1-{MAX_WORKOUT_ROWS}, default {DEFAULT_WORKOUT_ROWS}.",
                },
            },
        },
    ),
    ReadTool(
        "get_workout_detail",
        "Inspect the complete exercise and set-by-set breakdown (weight, reps, set type, RPE, "
        "estimated 1RM, supersets, notes) of one workout. Pass a workout ID or a date (YYYY-MM-DD).",
        {
            "type": "object",
            "properties": {
                "workout_id_or_date": {
                    "type": "string",
                    "description": "HEVY workout UUID or local date YYYY-MM-DD.",
                }
            },
            "required": ["workout_id_or_date"],
        },
    ),
    ReadTool(
        "get_exercise_history",
        "Show session-by-session progression for one exercise across the athlete's history: "
        "date, working sets, top set, estimated 1RM, total volume, and average RPE.",
        {
            "type": "object",
            "properties": {
                "exercise_name": {
                    "type": "string",
                    "description": "Exercise title (exact or substring, e.g. 'Bench Press', 'Squat').",
                },
                "limit": {
                    "type": "integer",
                    "description": f"1-{MAX_EXERCISE_SESSIONS}, default {DEFAULT_EXERCISE_SESSIONS}.",
                },
            },
            "required": ["exercise_name"],
        },
    ),
    ReadTool(
        "get_muscle_volume",
        "Weekly hard sets per muscle group (Monday to Sunday, newest first), counting primary "
        "muscle at 1.0 set and secondary muscles at 0.5 set, for up to 26 weeks.",
        {
            "type": "object",
            "properties": {
                "weeks": {
                    "type": "integer",
                    "description": f"1-{MAX_WEEKS}, default {DEFAULT_WEEKS}.",
                },
                "muscle_group": {
                    "type": "string",
                    "description": "Optional single muscle group to focus on (e.g. chest, lats).",
                },
            },
        },
    ),
    ReadTool(
        "get_routines",
        "List the athlete's cached HEVY routines with their routine IDs, folder names, exercises, "
        "exercise_template_id values, sets, rep targets/ranges, and rest seconds.",
        {
            "type": "object",
            "properties": {
                "folder": {
                    "type": "string",
                    "description": "Optional case-insensitive folder or routine title filter.",
                }
            },
        },
    ),
    ReadTool(
        "get_prs",
        "List personal records (estimated 1RM and top session volume) across the athlete's most "
        "trained lifts, or for a specific exercise.",
        {
            "type": "object",
            "properties": {
                "exercise_name": {
                    "type": "string",
                    "description": "Optional exercise title filter (case-insensitive substring).",
                }
            },
        },
    ),
    ReadTool(
        "search_exercise_templates",
        "Search the athlete's synced HEVY exercise templates to find exact `exercise_template_id` "
        "values, equipment, and muscle groups. Always use this before calling "
        "`propose_routine_change` with new exercises.",
        {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search text in exercise title (e.g. 'Incline Dumbbell', 'Row').",
                },
                "muscle_group": {
                    "type": "string",
                    "description": "Optional primary muscle group filter (e.g. chest, lats, quadriceps).",
                },
            },
        },
    ),
)

READ_TOOL_NAMES = frozenset(t.name for t in READ_TOOLS)


class _ArgError(ValueError):
    """Invalid tool argument; surfaced to the model as text."""


def _day_arg(args: dict, key: str) -> date | None:
    raw = args.get(key)
    if raw in (None, ""):
        return None
    day = parse_day(raw)
    if day is None or len(str(raw)) < 10:
        raise _ArgError(f"{key} must be a date like 2026-11-14, got {raw!r}")
    return day


def _int_arg(args: dict, key: str, default: int, low: int, high: int) -> int:
    raw = args.get(key)
    if raw in (None, ""):
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise _ArgError(f"{key} must be a whole number, got {raw!r}") from None
    return max(low, min(high, value))


def _text_arg(args: dict, key: str) -> str:
    value = args.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise _ArgError(f"{key} must be text, got {value!r}")
    return value.strip()


def search_workouts(workouts: list[dict], args: dict, units: UnitSystem) -> str:
    start, end = _day_arg(args, "date_from"), _day_arg(args, "date_to")
    title_q = _text_arg(args, "title_contains").lower()
    ex_q = _text_arg(args, "exercise_name").lower()
    muscle_q = (
        _normalize_muscle(_text_arg(args, "muscle_group"))
        if _text_arg(args, "muscle_group")
        else ""
    )
    sort_by = _text_arg(args, "sort_by") or "date"
    if sort_by not in SORTS:
        raise _ArgError(f"sort_by must be one of {', '.join(SORTS)}, got {sort_by!r}")
    limit = _int_arg(args, "limit", DEFAULT_WORKOUT_ROWS, 1, MAX_WORKOUT_ROWS)

    matched = []
    for w in workouts:
        day = parse_day(w.get("local_date"))
        if day is None or (start and day < start) or (end and day > end):
            continue
        if title_q and title_q not in (w.get("title") or "").lower():
            continue
        if ex_q:
            if not any(ex_q in (e.get("title") or "").lower() for e in w.get("exercises") or []):
                continue
        if muscle_q:
            muscles = {_normalize_muscle(m) for m in w.get("primary_muscles") or []}
            for e in w.get("exercises") or []:
                muscles.add(_normalize_muscle(e.get("primary_muscle_group")))
            if muscle_q not in muscles:
                continue
        matched.append(w)

    field, label = SORTS[sort_by]
    matched.sort(
        key=lambda w: (str(w.get("local_date") or ""), str(w.get("id") or "")), reverse=True
    )
    if sort_by != "date":
        matched.sort(key=lambda w: (w.get(field) is None, -(float(w.get(field) or 0))))

    if not matched:
        return f"No workouts matched across {len(workouts)} logged sessions."

    shown = matched[:limit]
    table = build_training_log(shown, "lifting", units)
    ids = ", ".join(f"{w.get('local_date')}={w.get('id')}" for w in shown[:10])
    return (
        f"{len(matched)} matching workouts; showing {len(shown)}, {label}.\n"
        f"{table}\n"
        f"Workout IDs (pass to get_workout_detail): {ids}"
    )


def get_workout_detail(workouts: list[dict], args: dict, units: UnitSystem) -> str:
    ref = _text_arg(args, "workout_id_or_date")
    if not ref:
        raise _ArgError("workout_id_or_date is required")

    target = next((w for w in workouts if str(w.get("id")) == ref), None)
    if target is None:
        day = parse_day(ref) if len(ref) >= 10 else None
        if day is not None:
            same_day = [w for w in workouts if parse_day(w.get("local_date")) == day]
            if same_day:
                target = max(same_day, key=lambda w: float(w.get("total_volume_kg") or 0.0))
    if target is None:
        return f"No workout found matching {ref!r}."

    lines = [
        f"Workout: {target.get('title') or 'Workout'} ({fmt_day(target.get('local_date'))}) [id: {target.get('id')}]",
        f"Working sets: {target.get('total_working_sets', 0)} | "
        f"Volume: {format_value(target.get('total_volume_kg', 0), Quantity.MASS, units)}"
        + (f" | Avg set RPE: {target['avg_rpe']:g}" if target.get("avg_rpe") is not None else "")
        + (
            f" | Session RPE: {target['perceived_exertion']:g}/10"
            if target.get("perceived_exertion") is not None
            else ""
        ),
    ]
    if target.get("description"):
        lines.append(f"HEVY notes: {target['description'].strip()}")
    if target.get("user_notes"):
        lines.append(f"Athlete notes: {target['user_notes'].strip()}")
    for ex in target.get("exercises") or []:
        muscle = ex.get("primary_muscle_group") or ""
        header = f"\n- {ex.get('title', 'Exercise')}" + (f" ({muscle})" if muscle else "")
        if ex.get("exercise_template_id"):
            header += f" [template: {ex['exercise_template_id']}]"
        lines.append(header)
        if ex.get("notes"):
            lines.append(f"  Note: {ex['notes'].strip()}")
        for i, s in enumerate(ex.get("sets") or [], start=1):
            e1rm = (
                f" (e1RM {format_value(s['e1rm_kg'], Quantity.MASS, units, decimals=1)})"
                if s.get("e1rm_kg")
                else ""
            )
            lines.append(f"  {i}. {format_set_compact(s, units)}{e1rm}")
    return "\n".join(lines)


def get_exercise_history(workouts: list[dict], args: dict, units: UnitSystem, today: date) -> str:
    query = _text_arg(args, "exercise_name")
    if not query:
        raise _ArgError("exercise_name is required")
    limit = _int_arg(args, "limit", DEFAULT_EXERCISE_SESSIONS, 1, MAX_EXERCISE_SESSIONS)
    needle = query.lower()

    # Find matching distinct exercise titles
    matches: dict[str, str] = {}
    for w in workouts:
        for ex in w.get("exercises") or []:
            title = ex.get("title") or ""
            if needle in title.lower():
                key = ex.get("exercise_template_id") or title.lower()
                matches[key] = title

    if not matches:
        return f"No sessions found with an exercise matching {query!r}."

    # Pick exact match if available, otherwise the first/most common match
    exact = [k for k, t in matches.items() if t.lower() == needle]
    chosen_key = exact[0] if exact else next(iter(matches))
    chosen_title = matches[chosen_key]

    prog = compute_exercise_progression(workouts, chosen_key)
    points = prog["points"]
    if not points:
        return f"No working sets logged for {chosen_title}."

    shown = list(reversed(points))[:limit]
    lines = [
        f"Exercise history for {chosen_title} (newest first, {len(shown)} of {len(points)} sessions):"
    ]
    if len(matches) > 1 and not exact:
        others = [t for k, t in matches.items() if k != chosen_key][:4]
        lines.append(f"(Other matching exercises: {', '.join(others)})")
    lines.append("Date           | Sets | Top Set         | Est. 1RM   | Volume       | Avg RPE")
    for p in shown:
        top_w = (
            format_value(p["top_weight_kg"], Quantity.MASS, units, decimals=1)
            if p.get("top_weight_kg") is not None
            else "BW"
        )
        top_set = f"{top_w}×{p['top_reps']}" if p.get("top_reps") is not None else top_w
        e1rm = (
            format_value(p["best_e1rm_kg"], Quantity.MASS, units, decimals=1)
            if p.get("best_e1rm_kg") is not None
            else "—"
        )
        vol = format_value(p["volume_kg"], Quantity.MASS, units, decimals=0)
        rpe = f"{p['avg_rpe']:.1f}" if p.get("avg_rpe") is not None else "—"
        lines.append(
            f"{fmt_day(p['date']):14s} | {p['working_sets']:4d} | {top_set:15s} | {e1rm:10s} | {vol:12s} | {rpe}"
        )
    return "\n".join(lines)


def get_muscle_volume(workouts: list[dict], args: dict, today: date) -> str:
    weeks = _int_arg(args, "weeks", DEFAULT_WEEKS, 1, MAX_WEEKS)
    muscle_filter = (
        _normalize_muscle(_text_arg(args, "muscle_group"))
        if _text_arg(args, "muscle_group")
        else ""
    )
    this_monday = monday_of(today)
    by_week: dict[date, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for w in workouts:
        d = parse_day(w.get("local_date"))
        if d is None or d > today:
            continue
        wk = monday_of(d)
        for ex in w.get("exercises") or []:
            working = sum(1 for s in ex.get("sets") or [] if s.get("set_type") != "warmup")
            if working <= 0:
                continue
            p = _normalize_muscle(ex.get("primary_muscle_group"))
            by_week[wk][p] += working
            for sec in ex.get("secondary_muscle_groups") or []:
                sk = _normalize_muscle(sec)
                if sk and sk != p:
                    by_week[wk][sk] += working * SECONDARY_SET_CREDIT

    lines = [
        f"Weekly hard sets per muscle group, newest first (primary=1.0, secondary={SECONDARY_SET_CREDIT}):"
    ]
    for k in range(weeks):
        wk = this_monday - timedelta(weeks=k)
        tag = " (in progress)" if k == 0 else ""
        counts = by_week.get(wk, {})
        if muscle_filter:
            val = round(counts.get(muscle_filter, 0.0), 1)
            lines.append(f"{fmt_day(wk)}{tag}: {format_muscle_label(muscle_filter)} {val:g} sets")
        else:
            if not counts:
                lines.append(f"{fmt_day(wk)}{tag}: 0 sets")
            else:
                top = sorted(counts.items(), key=lambda kv: -kv[1])[:8]
                summary = ", ".join(f"{format_muscle_label(m)} {round(v, 1):g}" for m, v in top)
                lines.append(f"{fmt_day(wk)}{tag}: {summary}")
    return "\n".join(lines)


def get_routines(routines: list[dict], args: dict, units: UnitSystem) -> str:
    needle = _text_arg(args, "folder").lower()
    filtered = [
        r
        for r in routines
        if not needle
        or needle in (r.get("folder_title") or "").lower()
        or needle in (r.get("title") or "").lower()
    ]
    if not filtered:
        return f"No HEVY routines found{' matching ' + repr(needle) if needle else ''}."

    lines = [f"Cached HEVY routines ({len(filtered)}):"]
    for r in filtered:
        folder = f" [{r['folder_title']}]" if r.get("folder_title") else ""
        lines.append(f"\n### {r.get('title', 'Routine')}{folder} (routine_id: {r.get('id')})")
        if r.get("notes"):
            lines.append(f"Notes: {r['notes'].strip()}")
        for ex in r.get("exercises") or []:
            tid = ex.get("exercise_template_id") or ""
            rest = f", rest {ex['rest_seconds']}s" if ex.get("rest_seconds") else ""
            sets = ex.get("sets") or []
            set_strs = []
            for s in sets:
                w = (
                    format_value(s["weight_kg"], Quantity.MASS, units, decimals=1)
                    if s.get("weight_kg") is not None
                    else "BW"
                )
                if s.get("rep_range_start") is not None and s.get("rep_range_end") is not None:
                    r_txt = f"{s['rep_range_start']}-{s['rep_range_end']}"
                elif s.get("reps") is not None:
                    r_txt = str(s["reps"])
                else:
                    r_txt = "—"
                prefix = (
                    f"[{s['set_type']}] " if s.get("set_type") and s["set_type"] != "normal" else ""
                )
                set_strs.append(f"{prefix}{w}×{r_txt}")
            lines.append(
                f"  - {ex.get('title', 'Exercise')} (template: {tid}{rest}): " + ", ".join(set_strs)
            )
    return "\n".join(lines)


def get_prs(workouts: list[dict], args: dict, units: UnitSystem, today: date) -> str:
    needle = _text_arg(args, "exercise_name").lower()
    records = compute_personal_records(workouts, today, units, top_n=50 if needle else 12)
    if needle:
        records = [r for r in records if needle in (r.get("label") or "").lower()]
    if not records:
        return "No personal records computed yet (need at least 4 sessions and 14 days of history)."
    lines = ["Personal records (estimated 1RM & session volume):"]
    for r in records[:20]:
        prev_obj = r.get("previous")
        prev = f" (prev {prev_obj['formatted']})" if isinstance(prev_obj, dict) else ""
        badge = " [NEW]" if r.get("is_new") else ""
        lines.append(f"- {r['label']}: {r['formatted']} on {fmt_day(r['date'])}{prev}{badge}")
    return "\n".join(lines)


def search_exercise_templates(templates: dict[str, dict[str, Any]], args: dict) -> str:
    q = _text_arg(args, "query").lower()
    muscle = (
        _normalize_muscle(_text_arg(args, "muscle_group"))
        if _text_arg(args, "muscle_group")
        else ""
    )
    if not templates:
        return (
            "No HEVY exercise templates synced yet. Ask the athlete to sync templates in Settings."
        )

    matches = []
    for tid, t in templates.items():
        title = t.get("title") or ""
        p = _normalize_muscle(t.get("primary_muscle_group"))
        if q and q not in title.lower():
            continue
        if muscle and p != muscle:
            continue
        matches.append(t)

    matches.sort(key=lambda t: (not t.get("is_custom"), (t.get("title") or "").lower()))
    if not matches:
        return f"No exercise templates matched query={q!r} muscle_group={muscle!r}."

    shown = matches[:MAX_TEMPLATES]
    lines = [f"Matching HEVY exercise templates ({len(shown)} of {len(matches)}):"]
    for t in shown:
        sec = ", ".join(t.get("secondary_muscle_groups") or [])
        sec_str = f" (sec: {sec})" if sec else ""
        eq = f" [{t['equipment']}]" if t.get("equipment") else ""
        lines.append(
            f"- {t['title']}{eq} | id={t['id']} | primary={t.get('primary_muscle_group') or 'other'}{sec_str}"
        )
    return "\n".join(lines)


def run_read_tool(
    name: str,
    args: dict,
    *,
    load_workouts: Callable[[], list[dict]],
    load_routines: Callable[[], list[dict]],
    load_templates: Callable[[], dict[str, dict]],
    units: UnitSystem,
    today: date,
) -> str:
    """Execute one strength lookup tool. Argument errors return text, never raise."""
    try:
        if name == "search_workouts":
            return search_workouts(load_workouts(), args, units)
        if name == "get_workout_detail":
            return get_workout_detail(load_workouts(), args, units)
        if name == "get_exercise_history":
            return get_exercise_history(load_workouts(), args, units, today)
        if name == "get_muscle_volume":
            return get_muscle_volume(load_workouts(), args, today)
        if name == "get_routines":
            return get_routines(load_routines(), args, units)
        if name == "get_prs":
            return get_prs(load_workouts(), args, units, today)
        if name == "search_exercise_templates":
            return search_exercise_templates(load_templates(), args)
    except _ArgError as exc:
        return f"Error: {exc}"
    return f"Unknown tool: {name}"
