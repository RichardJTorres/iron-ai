"""Athlete profile for Iron AI (shared + lifting sections)."""

import copy
from dataclasses import dataclass

from .body_metrics import normalize_personal
from .units import DEFAULT_UNIT_SYSTEM, Quantity, UnitSystem, format_value

SECTIONS = ("shared", "lifting")
DISCIPLINE_KEYS = ("lifting",)
DISCIPLINES_BY_MODE: dict[str, tuple[str, ...]] = {"lifting": ("lifting",)}

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_WEEKDAY_LABELS = {
    "mon": "Mon",
    "tue": "Tue",
    "wed": "Wed",
    "thu": "Thu",
    "fri": "Fri",
    "sat": "Sat",
    "sun": "Sun",
}


@dataclass(frozen=True)
class DisciplineSpec:
    title: str
    since_label: str
    volume_label: str
    focus_label: str
    focus_options: dict[str, str]
    bests: tuple[tuple[str, str], ...]
    gear_label: str


DISCIPLINES: dict[str, DisciplineSpec] = {
    "lifting": DisciplineSpec(
        title="Lifting",
        since_label="Lifting since",
        volume_label="Sessions per week",
        focus_label="Training style",
        focus_options={
            "general_strength": "General Strength",
            "powerlifting": "Powerlifting",
            "bodybuilding": "Bodybuilding / Hypertrophy",
            "olympic": "Olympic Weightlifting",
            "crossfit": "CrossFit / Functional Fitness",
            "calisthenics": "Calisthenics / Bodyweight",
            "athletic": "Athletic Performance",
            "beginner": "Beginner / Getting Started",
        },
        bests=(
            ("squat_1rm", "Squat 1RM"),
            ("deadlift_1rm", "Deadlift 1RM"),
            ("bench_press_1rm", "Bench press 1RM"),
            ("overhead_press_1rm", "Overhead press 1RM"),
            ("other", "Other"),
        ),
        gear_label="Equipment & Gym Setup",
    ),
}

SHARED_DEFAULTS: dict = {
    "personal": {
        "name": "",
        "gender": "",
        "date_of_birth": "",
        "height_cm": None,
        "weight_kg": None,
    },
    "goals": "",
    "availability": {
        "sessions_per_week": None,
        "preferred_days": [],
        "notes": "",
    },
    "injuries_and_health": "",
    "other_notes": "",
    "coach_voice": "",
}


def _discipline_defaults(name: str) -> dict:
    return {
        "since": "",
        "volume": "",
        "focus": "",
        "background": "",
        "bests": {key: "" for key, _ in DISCIPLINES[name].bests},
        "gear": "",
    }


def get_default_section(section: str) -> dict:
    if section == "shared":
        return copy.deepcopy(SHARED_DEFAULTS)
    if section in DISCIPLINES:
        return _discipline_defaults(section)
    raise KeyError(section)


def get_default_fields() -> dict:
    doc = get_default_section("shared")
    for name in DISCIPLINE_KEYS:
        doc[name] = _discipline_defaults(name)
    return doc


def with_defaults(fields: dict | None) -> dict:
    doc = get_default_fields()
    for key, val in (fields or {}).items():
        base = doc.get(key)
        if isinstance(val, dict) and isinstance(base, dict):
            for sub, subval in val.items():
                if isinstance(subval, dict) and isinstance(base.get(sub), dict):
                    base[sub] = {**base[sub], **subval}
                else:
                    base[sub] = subval
        else:
            doc[key] = val
    return doc


def disciplines_for_mode(mode: str = "lifting") -> tuple[str, ...]:
    return DISCIPLINES_BY_MODE.get(mode, ("lifting",))


def _v(val: object) -> str:
    return str(val).strip() if val not in (None, "", [], {}) else ""


def _section(title: str, lines: list[str]) -> str:
    body = "\n".join(line for line in lines if line)
    return f"### {title}\n{body}" if body else ""


def _render_personal(fields: dict, units: UnitSystem) -> str:
    p = normalize_personal(fields.get("personal") or {})
    height, weight = p.get("height_cm"), p.get("weight_kg")
    lines = [
        f"Name: {_v(p.get('name'))}" if _v(p.get("name")) else "",
        f"Gender: {_v(p.get('gender'))}" if _v(p.get("gender")) else "",
        f"Date of birth: {_v(p.get('date_of_birth'))}" if _v(p.get("date_of_birth")) else "",
        f"Height: {format_value(height, Quantity.HEIGHT, units)}" if height else "",
        f"Weight: {format_value(weight, Quantity.MASS, units, decimals=1)}" if weight else "",
        f"Body notes: {_v(p.get('body_notes'))}" if _v(p.get("body_notes")) else "",
    ]
    return _section("Personal", lines)


def _render_availability(fields: dict) -> str:
    a = fields.get("availability") or {}
    days = [d for d in WEEKDAYS if d in (a.get("preferred_days") or [])]
    lines = [
        (
            f"Sessions per week: {_v(a.get('sessions_per_week'))}"
            if _v(a.get("sessions_per_week"))
            else ""
        ),
        f"Preferred training days: {', '.join(_WEEKDAY_LABELS[d] for d in days)}" if days else "",
        f"Notes: {_v(a.get('notes'))}" if _v(a.get("notes")) else "",
    ]
    return _section("Weekly Availability", lines)


def _bests_lines(spec: DisciplineSpec, bests: dict) -> list[str]:
    return [f"{label}: {_v(bests.get(key))}" for key, label in spec.bests if _v(bests.get(key))]


def _render_lifting(fields: dict) -> list[str]:
    spec, d = DISCIPLINES["lifting"], fields.get("lifting") or {}
    focus = _v(d.get("focus"))
    background = _section(
        "Lifting Background",
        [
            f"{spec.since_label}: {_v(d.get('since'))}" if _v(d.get("since")) else "",
            f"{spec.volume_label}: {_v(d.get('volume'))}" if _v(d.get("volume")) else "",
            f"{spec.focus_label}: {spec.focus_options.get(focus, focus)}" if focus else "",
            f"Background: {_v(d.get('background'))}" if _v(d.get("background")) else "",
        ],
    )
    bests = _section("Lifting Bests", _bests_lines(spec, d.get("bests") or {}))
    gear = _section(spec.gear_label, [_v(d.get("gear"))]) if _v(d.get("gear")) else ""
    return [s for s in (background, bests, gear) if s]


def profile_to_text(
    fields: dict | None, mode: str = "lifting", units: UnitSystem = DEFAULT_UNIT_SYSTEM
) -> str:
    if not fields:
        return ""
    sections: list[str] = [
        _render_personal(fields, units),
        f"### Long-term Goals\n{_v(fields.get('goals'))}" if _v(fields.get("goals")) else "",
        _render_availability(fields),
        *_render_lifting(fields),
        (
            f"### Injuries & Health\n{_v(fields.get('injuries_and_health'))}"
            if _v(fields.get("injuries_and_health"))
            else ""
        ),
        (
            f"### Other Notes\n{_v(fields.get('other_notes'))}"
            if _v(fields.get("other_notes"))
            else ""
        ),
    ]
    sections = [s for s in sections if s]
    if not sections:
        return ""
    return "## Athlete Profile\n\n" + "\n\n".join(sections)


def profile_completeness(fields: dict | None, mode: str = "lifting") -> dict:
    doc = with_defaults(fields)
    spec = DISCIPLINES["lifting"]
    checks = [
        ("personal.height_cm", "Height", 1, lambda f: _v(f["personal"].get("height_cm"))),
        ("personal.weight_kg", "Weight", 1, lambda f: _v(f["personal"].get("weight_kg"))),
        ("goals", "Long-term goals", 3, lambda f: _v(f.get("goals"))),
        (
            "availability.sessions_per_week",
            "Sessions per week",
            2,
            lambda f: _v(f["availability"].get("sessions_per_week")),
        ),
        ("injuries_and_health", "Injuries & health", 2, lambda f: _v(f.get("injuries_and_health"))),
        ("lifting.since", spec.since_label, 1, lambda f: _v(f["lifting"].get("since"))),
        ("lifting.focus", spec.focus_label, 2, lambda f: _v(f["lifting"].get("focus"))),
        (
            "lifting.bests",
            "Lifting bests",
            2,
            lambda f: any(_v(x) for x in f["lifting"].get("bests", {}).values()),
        ),
        ("lifting.gear", spec.gear_label, 2, lambda f: _v(f["lifting"].get("gear"))),
    ]
    total = sum(w for _, _, w, _ in checks)
    done = 0
    missing = []
    for path, label, weight, getter in checks:
        if getter(doc):
            done += weight
        else:
            missing.append({"path": path, "label": label, "weight": weight})
    missing.sort(key=lambda m: -m["weight"])
    return {"percent": round(100 * done / total) if total else 100, "missing": missing}


def profile_update_fields() -> dict[str, str]:
    fields = {
        "goals": "Long-term goals",
        "injuries_and_health": "Injuries & health",
        "other_notes": "Other notes",
        "availability.notes": "Availability notes",
        "availability.sessions_per_week": "Sessions per week",
        "availability.preferred_days": "Preferred training days",
    }
    spec = DISCIPLINES["lifting"]
    fields["lifting.since"] = spec.since_label
    fields["lifting.volume"] = spec.volume_label
    fields["lifting.focus"] = spec.focus_label
    fields["lifting.background"] = "Lifting background"
    fields["lifting.gear"] = spec.gear_label
    for key, label in spec.bests:
        fields[f"lifting.bests.{key}"] = f"Lifting best: {label}"
    return fields


def _get_path(doc: dict, path: list[str]) -> object:
    cur: object = doc
    for part in path:
        cur = cur.get(part) if isinstance(cur, dict) else None
    return cur


def build_profile_proposal(args: dict, current: dict | None) -> dict:
    path = _v(args.get("field"))
    allowed = profile_update_fields()
    if path not in allowed:
        raise ValueError(f"Unknown profile field '{path}'. Allowed: {', '.join(sorted(allowed))}")
    op = _v(args.get("op")) or "set"
    if op not in ("set", "append"):
        raise ValueError("op must be 'set' or 'append'")
    raw = args.get("value")
    value = raw.strip() if isinstance(raw, str) else raw
    if value in (None, ""):
        raise ValueError("value is required")

    parts = path.split(".")
    section = parts[0] if parts[0] in DISCIPLINES else "shared"
    inner = parts[1:] if section != "shared" else parts
    doc = with_defaults(current)
    existing = _get_path(doc[section] if section != "shared" else doc, inner)

    if path == "availability.preferred_days":
        days = [d.strip().lower()[:3] for d in str(value).replace(";", ",").split(",") if d.strip()]
        if not days or any(d not in WEEKDAYS for d in days):
            raise ValueError("preferred_days must be weekdays like 'mon, wed, fri'")
        new = [d for d in WEEKDAYS if d in days]
    elif path == "availability.sessions_per_week":
        try:
            new = int(str(value).strip().split()[0])
        except (ValueError, IndexError):
            raise ValueError(f"{path} must be a whole number")
        if not 0 <= new <= 14:
            raise ValueError(f"{path} must be between 0 and 14")
    elif parts[-1] == "focus":
        options = DISCIPLINES[section].focus_options
        text = str(value).strip().lower()
        by_label = {label.lower(): k for k, label in options.items()}
        key = (
            text.replace(" ", "_") if text.replace(" ", "_") in options else by_label.get(text, "")
        )
        if key not in options:
            raise ValueError(f"focus must be one of: {', '.join(options)}")
        new = key
    else:
        text = str(value)
        base = _v(existing)
        new = f"{base}\n{text}" if op == "append" and base else text

    fields: dict = {}
    cursor = fields
    for part in inner[:-1]:
        cursor[part] = {}
        cursor = cursor[part]
    cursor[inner[-1]] = new
    if parts[0] in ("availability", "personal"):
        fields = {parts[0]: {inner[-1]: new}}
    return {
        "section": section,
        "label": allowed[path],
        "op": op,
        "current": existing if existing not in (None, "", []) else None,
        "proposed": new,
        "fields": fields,
    }
