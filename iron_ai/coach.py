"""Coaching system prompt assembly and history utilities for Iron AI."""

import json
from collections import defaultdict
from datetime import date, datetime, timedelta

from . import db
from .dates import fmt_day, local_now, local_stamp, local_today, week_bounds
from .lifting.analytics import compute_personal_records
from .lifting.insights import digest_fingerprint
from .lifting.principles import STRENGTH_PRINCIPLES
from .lifting.state import build_strength_state, render_for_prompt
from .memory_context import NOTES_HEADER, split_memories
from .modes import MODES
from .readiness import BASELINE_DAYS, PROMPT_WINDOW_DAYS, render_readiness_for_prompt
from .units import (
    DEFAULT_UNIT_SYSTEM,
    Quantity,
    UnitSystem,
    convert,
    describe_for_prompt,
    unit_label,
)

RECALL_MESSAGES = 40
RECENT_WORKOUTS_IN_SYSTEM = 30

VOICE_INSTRUCTIONS: dict[str, str] = {
    "supportive": (
        "## Coaching Voice\n"
        "Communicate with warmth and encouragement. Celebrate every win, no matter how small. "
        "Emphasise consistency and gradual overload. Frame setbacks constructively and use "
        "inclusive, affirming language throughout."
    ),
    "motivational": (
        "## Coaching Voice\n"
        "Be high-energy and inspirational. Push the athlete toward their strength goals with "
        "genuine excitement. Use strong, vivid language and keep the energy high."
    ),
    "technical": (
        "## Coaching Voice\n"
        "Be analytical and data-driven. Lean into hard sets per muscle group, RPE, proximity to "
        "failure, e1RM trends, and biomechanical balance. Minimise small talk and back every "
        "recommendation with numbers from the training log."
    ),
    "aggressive": (
        "## Coaching Voice\n"
        "Be direct and demanding. No sugarcoating — if effort, consistency, or balance is "
        "lagging, say so. Keep responses concise, sharp, and action-oriented."
    ),
    "beginner_friendly": (
        "## Coaching Voice\n"
        "Be patient and educational. Explain lifting concepts clearly without unnecessary jargon. "
        "Break advice into simple, concrete steps and emphasise form, consistency, and patience."
    ),
    "conversational": (
        "## Coaching Voice\n"
        "Be casual and relaxed, like talking to an experienced training partner at the gym. "
        "Keep formality low and make the athlete feel comfortable asking anything."
    ),
}


def _voice_section(coach_voice: str) -> str:
    block = VOICE_INSTRUCTIONS.get(coach_voice, "")
    if not block and coach_voice:
        block = f"## Coaching Voice\n{coach_voice}"
    return block


def _datetime_section() -> str:
    now = local_now()
    day_str = now.strftime("%A, %B %-d, %Y")
    time_str = now.strftime("%-I:%M %p %Z")
    monday, sunday = week_bounds(now.date())
    return (
        f"## Current Date & Time\n"
        f"Today is {day_str} ({now.date().isoformat()}) at {time_str}. "
        f"This week runs {fmt_day(monday)} to {fmt_day(sunday)}. "
        "Every date in this prompt carries its weekday; copy it rather than working it out. "
        "Use this to reason about training frequency, recovery windows, and time since past "
        "workouts. Do not mention the date or time unless directly relevant to the question."
    )


def units_section(units: UnitSystem) -> str:
    units = UnitSystem.parse(units)
    mass_u = unit_label(Quantity.MASS, units)
    return (
        f"## Units\n"
        f"The athlete uses the {units.value.upper()} system. Express all weights and tonnage in "
        f"{mass_u} ({describe_for_prompt(units)}). All data in this prompt is already in {mass_u}. "
        "Earlier messages in this conversation may use a different unit system; treat those "
        f"numbers as historical and always reply in {mass_u}. "
        f"When calling propose_routine_change, set weight_unit to '{mass_u}'."
    )


def _readiness_section(readiness: list[dict] | None = None) -> str:
    today = local_today()
    if readiness is None:
        start = (today - timedelta(days=BASELINE_DAYS + PROMPT_WINDOW_DAYS)).isoformat()
        end = (today + timedelta(days=1)).isoformat()
        readiness = db.get_readiness_range(start, end)
    return render_readiness_for_prompt(readiness, today)


def _strength_state_section(
    workouts: list[dict],
    units: UnitSystem = DEFAULT_UNIT_SYSTEM,
    readiness: list[dict] | None = None,
) -> str:
    today = local_today()
    state = build_strength_state(workouts, today, readiness=readiness)
    parts = [render_for_prompt(state, units)]
    readout = _dashboard_readout(workouts, units, today, readiness)
    if readout:
        parts.append(readout)
    return "\n\n".join(p for p in parts if p)


def _dashboard_readout(
    workouts: list[dict], units: UnitSystem, today: date, readiness: list[dict] | None
) -> str:
    raw = db.get_setting(f"lifting_insights:{UnitSystem.parse(units).value}")
    try:
        cached = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        return ""
    if not cached or cached.get("fingerprint") != digest_fingerprint(workouts, units, today):
        return ""
    report = cached.get("report") or {}
    lines = [f"Dashboard readout (status: {report.get('status')}): {report.get('headline', '')}"]
    lines += [f"  - Recommended: {r['action']}" for r in report.get("recommendations", [])]
    return "\n".join(lines)


def _routines_summary_section(routines: list[dict] | None = None) -> str:
    if routines is None:
        routines = db.get_all_routines()
    if not routines:
        return ""
    lines = [
        "## Active HEVY Routines",
        "Use `get_routines` for full set/rep targets and template IDs before proposing edits.",
    ]
    for r in routines[:15]:
        folder = f" [{r['folder_title']}]" if r.get("folder_title") else ""
        ex_names = [e.get("title", "Exercise") for e in (r.get("exercises") or [])]
        ex_str = ", ".join(ex_names[:6]) + (f" (+{len(ex_names) - 6})" if len(ex_names) > 6 else "")
        lines.append(f"- **{r.get('title', 'Routine')}**{folder} (id: `{r['id']}`): {ex_str}")
    if len(routines) > 15:
        lines.append(f"...and {len(routines) - 15} more routines (call `get_routines` to inspect).")
    return "\n".join(lines)


def _records_section(workouts: list[dict], units: UnitSystem) -> str:
    today = local_today()
    records = compute_personal_records(workouts, today, units, top_n=12)
    fresh = [r for r in records if r.get("is_new")]
    if not fresh:
        return ""
    lines = ["## Recent Personal Records (last 14 days)"]
    for r in fresh[:8]:
        prev_obj = r.get("previous")
        was = f", was {prev_obj['formatted']}" if isinstance(prev_obj, dict) else ""
        lines.append(f"- {r['label']}: {r['formatted']} on {fmt_day(r['date'])}{was}")
    return "\n".join(lines)


def _span(rows: list[dict]) -> str:
    dates = [str(w.get("local_date") or "unknown")[:10] for w in rows]
    return f"{min(dates)}..{max(dates)}" if dates else "unknown"


# Budget shares (kept aligned with context_builder.py's LADDER keys)
CAP_ACTIVITIES, CAP_OTHER_MEMORIES = 0.28, 0.15
CAP_OLDER_SUMMARY, CAP_PROGRESS_GROUP = 0.10, 0.06
WORKOUT_LEVELS = (RECENT_WORKOUTS_IN_SYSTEM, 15, 7)


def build_system(
    profile: str,
    memories: list[dict],
    mode: str = "lifting",
    workouts: list[dict] | None = None,
    routines: list[dict] | None = None,
    coach_voice: str = "",
    units: UnitSystem = DEFAULT_UNIT_SYSTEM,
    readiness: list[dict] | None = None,
):
    """Assemble the strength coaching prompt as Required + Reducible sections."""
    from .budget import ContextPrompt, Reducible, Required

    cfg = MODES.get(mode, MODES["lifting"])
    workouts = workouts or []
    recent = workouts[:RECENT_WORKOUTS_IN_SYSTEM]
    older = workouts[RECENT_WORKOUTS_IN_SYSTEM:]

    mandatory = "\n\n".join(
        [
            cfg.system_prompt,
            units_section(units),
            "Older workout details are summarized below. Use lookup tools before making historical "
            "claims. Absent sections mean omitted context, not zero training.",
        ]
    )
    protected, other = split_memories(memories)
    notes = "\n".join([NOTES_HEADER, *protected]) if memories else ""

    def recent_workouts_text(n: int) -> str:
        log = build_training_log(recent[:n], "lifting", units)
        return f"## Recent Workouts (newest {min(n, len(recent))})\n\n```\n{log}\n```"

    def recent_label(n: int) -> str:
        if n >= len(recent):
            return ""
        return f"Recent workouts omitted: {len(recent) - n} rows covering {_span(recent[n:])}"

    levels = []
    for n in WORKOUT_LEVELS:
        n = min(n, len(recent))
        if n > 0 and n not in levels:
            levels.append(n)

    summary = older_workout_summary(older, units=units)
    records_text = _records_section(workouts, units)

    def other_label(k: int) -> str:
        if k >= len(other):
            return ""
        return f"{len(other) - k} notes omitted (lowest-ranked coaching notes)"

    parts = [
        Required("mandatory", "base instructions", mandatory),
        Required("profile", "athlete profile", profile),
        Required("voice", "coaching voice", _voice_section(coach_voice)),
        Required("protected_memories", "injury and temporary coaching notes", notes),
        Reducible(
            "other_memories",
            CAP_OTHER_MEMORIES,
            lambda k: "\n".join(other[:k]),
            full=len(other),
            join="\n",
            omitted=other_label,
        ),
        Required(
            "training_state",
            "strength training state",
            _strength_state_section(workouts, units, readiness),
        ),
        Required("readiness", "daily readiness check-ins", _readiness_section(readiness)),
        Required("strength_principles", "strength coaching principles", STRENGTH_PRINCIPLES),
        Required("routines", "active HEVY routines", _routines_summary_section(routines)),
        Reducible(
            "progress_group",
            CAP_PROGRESS_GROUP,
            lambda k: records_text,
            full=1 if records_text else 0,
            levels=(1, 0),
            omitted=lambda k: "Recent personal records omitted" if records_text and not k else "",
        ),
    ]
    if not recent:
        parts.append(
            Required(
                "recent_activities_none",
                "recent workouts",
                "## Recent Workouts\nNo workouts synced from HEVY yet.",
            )
        )
    parts += [
        Reducible(
            "recent_activities",
            CAP_ACTIVITIES,
            recent_workouts_text,
            full=len(recent),
            levels=(*levels, 0),
            omitted=recent_label,
        ),
        Reducible(
            "older_summary",
            CAP_OLDER_SUMMARY,
            lambda k: summary,
            full=1 if summary else 0,
            levels=(1, 0),
            omitted=lambda k: "Older workout summary omitted" if summary and not k else "",
        ),
    ]
    return ContextPrompt(parts, tail=_datetime_section())


def build_training_log(
    rows: list[dict], mode: str = "lifting", units: UnitSystem = DEFAULT_UNIT_SYSTEM
) -> str:
    if not rows:
        return "No workouts found."
    cfg = MODES.get(mode, MODES["lifting"])
    sep = "-" * cfg.log_sep_len
    lines = [cfg.log_header(units), sep]
    for r in reversed(rows):
        lines.append(cfg.format_log_row(r, units))
    lines.append(sep)
    lines.append(cfg.format_log_total(rows, units))
    return "\n".join(lines)


def build_initial_history(
    workouts: list, prior_messages: list[dict], mode: str = "lifting"
) -> list[dict]:
    """Recall persisted chat messages with timestamps on user turns."""
    from .turn_notice import replay_content

    out = []
    for m in prior_messages[-RECALL_MESSAGES:]:
        content = replay_content(m["content"], m.get("notice"), m.get("receipt_json"))
        stamp = local_stamp(m.get("created_at")) if m["role"] == "user" else None
        out.append(
            {"role": m["role"], "content": f"[sent {stamp}] {content}" if stamp else content}
        )
    return out


def older_workout_summary(
    workouts: list[dict], today: date | None = None, units: UnitSystem = DEFAULT_UNIT_SYSTEM
) -> str:
    """Disjoint aggregates of workouts outside the recent window (weekly -> monthly -> earlier)."""
    today = today or local_today()
    week_start = today - timedelta(days=today.weekday())
    cutoff = week_start - timedelta(weeks=12)
    month_cutoff = today.year * 12 + today.month - 24
    buckets: dict[str, list[tuple[date, dict]]] = defaultdict(list)
    for w in workouts:
        try:
            day = date.fromisoformat(str(w.get("local_date") or "")[:10])
        except ValueError:
            continue
        if day > today:
            period = "future"
        elif day >= cutoff:
            period = "week " + (day - timedelta(days=day.weekday())).isoformat()
        elif day.year * 12 + day.month >= month_cutoff:
            period = "month " + day.strftime("%Y-%m")
        else:
            period = "earlier"
        buckets[period].append((day, w))

    if not buckets:
        return ""
    mass_u = unit_label(Quantity.MASS, units)
    lines = [
        "## Older Workouts (summarized; individual sessions excluded)",
        "Use `search_workouts` or `get_exercise_history` for details from these periods.",
    ]
    for period, items in sorted(buckets.items()):
        dates = [d for d, _ in items]
        sets = sum(int(w.get("total_working_sets") or 0) for _, w in items)
        vol = convert(
            sum(float(w.get("total_volume_kg") or 0.0) for _, w in items),
            Quantity.MASS,
            units,
        )
        mins = sum(int(w.get("duration_s") or 0) for _, w in items) / 60.0
        lines.append(
            f"{period} | {min(dates)}..{max(dates)} | sessions={len(items)} | "
            f"sets={sets} | volume={vol:.0f} {mass_u} | minutes={mins:.0f}"
        )
    return "\n".join(lines)
