"""Pure, deterministic strength analytics and personal-record computations.

No DB access; every time-dependent function accepts ``today: date`` explicitly.
All weights are SI (kg); formatting happens at display boundaries.
"""

from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Any

from ..units import DEFAULT_UNIT_SYSTEM, Quantity, UnitSystem, format_value

SECONDARY_SET_CREDIT = 0.5
MIN_SESSIONS_FOR_RECORDS = 4
RECORD_MIN_HISTORY_DAYS = 14
RECORD_FRESH_DAYS = 14
DEFAULT_TOP_PR_EXERCISES = 10

# Canonical muscle-group buckets for balance ratios
PUSH_MUSCLES = frozenset({"chest", "shoulders", "triceps"})
PULL_MUSCLES = frozenset({"upper_back", "lats", "traps", "biceps", "forearms"})
QUAD_MUSCLES = frozenset({"quadriceps"})
POSTERIOR_MUSCLES = frozenset({"hamstrings", "glutes", "lower_back"})


def monday_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _parse_date(w: dict[str, Any]) -> date | None:
    raw = w.get("local_date") or ""
    try:
        return date.fromisoformat(raw[:10])
    except (TypeError, ValueError):
        return None


def _fill_weeks(first: date, last: date) -> list[date]:
    out: list[date] = []
    cur = first
    while cur <= last:
        out.append(cur)
        cur += timedelta(weeks=1)
    return out


def _rolling_avg(values: list[float], window: int = 4) -> list[float]:
    return [
        sum(values[max(0, i - (window - 1)) : i + 1])
        / len(values[max(0, i - (window - 1)) : i + 1])
        for i in range(len(values))
    ]


def _normalize_muscle(name: str | None) -> str:
    if not name:
        return "other"
    return str(name).strip().lower().replace(" ", "_")


def format_muscle_label(key: str) -> str:
    return key.replace("_", " ").title()


def compute_weekly_volume(workouts: list[dict], today: date) -> list[dict]:
    """Sum weighted tonnage (kg) per Monday–Sunday week with 4-week rolling average."""
    weekly: dict[date, float] = defaultdict(float)
    for w in workouts:
        d = _parse_date(w)
        vol = float(w.get("total_volume_kg") or 0.0)
        if d is None or d > today or vol <= 0:
            continue
        weekly[monday_of(d)] += vol
    if not weekly:
        return []
    current_wk = monday_of(today)
    weeks = _fill_weeks(min(weekly), current_wk)
    vals = [weekly.get(wk, 0.0) for wk in weeks]
    roll = _rolling_avg(vals, 4)
    return [
        {
            "week": wk.isoformat(),
            "value": round(v, 1),
            "rolling_avg": round(r, 1),
            "is_current": wk == current_wk,
        }
        for wk, v, r in zip(weeks, vals, roll)
    ]


def compute_weekly_sessions(workouts: list[dict], today: date) -> list[dict]:
    """Count sessions and total working sets per Monday–Sunday week."""
    sess: dict[date, int] = defaultdict(int)
    sets: dict[date, int] = defaultdict(int)
    for w in workouts:
        d = _parse_date(w)
        if d is None or d > today:
            continue
        wk = monday_of(d)
        sess[wk] += 1
        sets[wk] += int(w.get("total_working_sets") or 0)
    if not sess:
        return []
    current_wk = monday_of(today)
    weeks = _fill_weeks(min(sess), current_wk)
    vals = [float(sess.get(wk, 0)) for wk in weeks]
    roll = _rolling_avg(vals, 4)
    return [
        {
            "week": wk.isoformat(),
            "value": int(v),
            "working_sets": sets.get(wk, 0),
            "rolling_avg": round(r, 2),
            "is_current": wk == current_wk,
        }
        for wk, v, r in zip(weeks, vals, roll)
    ]


def compute_muscle_group_sets(
    workouts: list[dict], today: date, *, include_secondary: bool = True
) -> dict[str, Any]:
    """Weekly hard sets per muscle group (primary = 1.0, optional secondary = 0.5)."""
    weekly: dict[date, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    totals: dict[str, float] = defaultdict(float)

    for w in workouts:
        d = _parse_date(w)
        if d is None or d > today:
            continue
        wk = monday_of(d)
        for ex in w.get("exercises") or []:
            working_count = sum(1 for s in ex.get("sets") or [] if s.get("set_type") != "warmup")
            if working_count == 0:
                continue
            primary = _normalize_muscle(ex.get("primary_muscle_group"))
            weekly[wk][primary] += working_count
            totals[primary] += working_count
            if include_secondary:
                for sec in ex.get("secondary_muscle_groups") or []:
                    sec_key = _normalize_muscle(sec)
                    if sec_key and sec_key != primary:
                        credit = working_count * SECONDARY_SET_CREDIT
                        weekly[wk][sec_key] += credit
                        totals[sec_key] += credit

    if not weekly:
        return {"weeks": [], "categories": [], "labels": {}}

    current_wk = monday_of(today)
    weeks = _fill_weeks(min(weekly), current_wk)
    categories = [m for m, _ in sorted(totals.items(), key=lambda kv: -kv[1])]
    rows = []
    for wk in weeks:
        row: dict[str, Any] = {"week": wk.isoformat(), "is_current": wk == current_wk}
        bucket = weekly.get(wk, {})
        for cat in categories:
            val = bucket.get(cat, 0.0)
            row[cat] = round(val, 1)
        rows.append(row)
    return {
        "weeks": rows,
        "categories": categories,
        "labels": {c: format_muscle_label(c) for c in categories},
    }


def compute_rpe_trend(workouts: list[dict], today: date) -> list[dict]:
    """Per-session RPE trend (athlete session RPE if set, else avg working-set RPE)."""
    points: list[dict] = []
    for w in workouts:
        d = _parse_date(w)
        if d is None or d > today:
            continue
        rpe = w.get("perceived_exertion")
        if rpe is None:
            rpe = w.get("avg_rpe")
        if rpe is None:
            continue
        points.append({"date": d.isoformat(), "workout_id": w["id"], "rpe": round(float(rpe), 2)})
    points.sort(key=lambda p: (p["date"], p["workout_id"]))
    if not points:
        return []
    roll = _rolling_avg([p["rpe"] for p in points], 4)
    for p, r in zip(points, roll):
        p["rolling_avg"] = round(r, 2)
    return points


def list_trained_exercises(workouts: list[dict]) -> list[dict[str, Any]]:
    """Every exercise performed across history, ranked by working sets & sessions."""
    stats: dict[str, dict[str, Any]] = {}
    for w in workouts:
        d = w.get("local_date") or ""
        seen_in_workout: set[str] = set()
        for ex in w.get("exercises") or []:
            key = ex.get("exercise_template_id") or ex.get("title") or "Unknown"
            working = [s for s in ex.get("sets") or [] if s.get("set_type") != "warmup"]
            if not working:
                continue
            entry = stats.get(key)
            if entry is None:
                entry = {
                    "key": key,
                    "exercise_template_id": ex.get("exercise_template_id"),
                    "title": ex.get("title") or "Unknown",
                    "primary_muscle_group": ex.get("primary_muscle_group"),
                    "sessions": 0,
                    "working_sets": 0,
                    "best_e1rm_kg": None,
                    "best_weight_kg": None,
                    "last_date": "",
                }
                stats[key] = entry
            if key not in seen_in_workout:
                entry["sessions"] += 1
                seen_in_workout.add(key)
            entry["working_sets"] += len(working)
            if d > entry["last_date"]:
                entry["last_date"] = d
            for s in working:
                e1rm = s.get("e1rm_kg")
                if e1rm is not None and (
                    entry["best_e1rm_kg"] is None or e1rm > entry["best_e1rm_kg"]
                ):
                    entry["best_e1rm_kg"] = e1rm
                wt = s.get("weight_kg")
                if wt is not None and (
                    entry["best_weight_kg"] is None or wt > entry["best_weight_kg"]
                ):
                    entry["best_weight_kg"] = wt

    return sorted(
        stats.values(),
        key=lambda e: (-e["sessions"], -e["working_sets"], e["title"].lower()),
    )


def compute_exercise_progression(
    workouts: list[dict],
    exercise_key: str,
) -> dict[str, Any]:
    """Chronological progression for one exercise (matched by template id or case-insensitive title)."""
    needle = exercise_key.strip().lower()
    points: list[dict[str, Any]] = []
    title_out = exercise_key
    muscle_out = None

    for w in workouts:
        d = _parse_date(w)
        if d is None:
            continue
        matched_sets: list[dict] = []
        for ex in w.get("exercises") or []:
            tid = (ex.get("exercise_template_id") or "").strip().lower()
            t = (ex.get("title") or "").strip().lower()
            if needle == tid or needle == t:
                title_out = ex.get("title") or title_out
                muscle_out = ex.get("primary_muscle_group") or muscle_out
                matched_sets.extend(
                    s for s in ex.get("sets") or [] if s.get("set_type") != "warmup"
                )
        if not matched_sets:
            continue
        e1rms = [s["e1rm_kg"] for s in matched_sets if s.get("e1rm_kg") is not None]
        weights = [s["weight_kg"] for s in matched_sets if s.get("weight_kg") is not None]
        rpes = [s["rpe"] for s in matched_sets if s.get("rpe") is not None]
        volume = sum(
            float(s.get("weight_kg") or 0.0) * int(s.get("reps") or 0) for s in matched_sets
        )
        top_set = max(
            matched_sets,
            key=lambda s: (float(s.get("weight_kg") or 0.0), int(s.get("reps") or 0)),
        )
        points.append(
            {
                "date": d.isoformat(),
                "workout_id": w["id"],
                "workout_title": w.get("title") or "Workout",
                "working_sets": len(matched_sets),
                "best_e1rm_kg": round(max(e1rms), 1) if e1rms else None,
                "top_weight_kg": round(max(weights), 1) if weights else None,
                "top_reps": top_set.get("reps"),
                "volume_kg": round(volume, 1),
                "avg_rpe": round(sum(rpes) / len(rpes), 2) if rpes else None,
            }
        )

    points.sort(key=lambda p: (p["date"], p["workout_id"]))
    return {
        "exercise": title_out,
        "primary_muscle_group": muscle_out,
        "points": points,
    }


def compute_personal_records(
    workouts: list[dict],
    today: date,
    units: UnitSystem = DEFAULT_UNIT_SYSTEM,
    top_n: int = DEFAULT_TOP_PR_EXERCISES,
) -> list[dict[str, Any]]:
    """Personal records across history (e1RM per top weighted lift + biggest session volume)."""
    dated = [(d, w) for w in workouts if (d := _parse_date(w)) is not None and d <= today]
    if len(dated) < MIN_SESSIONS_FOR_RECORDS:
        return []
    earliest = min(d for d, _ in dated)
    if (today - earliest).days < RECORD_MIN_HISTORY_DAYS:
        return []

    def mass(v: float) -> str:
        return format_value(v, Quantity.MASS, units, decimals=1)

    def _best_entry(entries: list[tuple[date, str, float]]):
        if not entries:
            return None
        return min(entries, key=lambda e: (-e[2], e[0], e[1]))

    def _build_rec(rec_id: str, label: str, entries: list[tuple[date, str, float]]):
        top = _best_entry(entries)
        if top is None:
            return None
        when, wid, val = top
        prev = _best_entry([e for e in entries if e[0] < when])
        return {
            "id": rec_id,
            "label": label,
            "value": val,
            "formatted": mass(val),
            "date": when.isoformat(),
            "workout_id": wid,
            "is_new": (today - when).days < RECORD_FRESH_DAYS,
            "previous": (
                {"value": prev[2], "formatted": mass(prev[2]), "date": prev[0].isoformat()}
                if prev
                else None
            ),
        }

    # Rank exercises by working sets that have a computable e1RM
    counts: Counter[str] = Counter()
    e1rm_entries: dict[str, list[tuple[date, str, float]]] = defaultdict(list)
    session_vol_entries: list[tuple[date, str, float]] = []

    for d, w in dated:
        vol = float(w.get("total_volume_kg") or 0.0)
        if vol > 0:
            session_vol_entries.append((d, w["id"], round(vol, 1)))
        best_in_session: dict[str, float] = {}
        for ex in w.get("exercises") or []:
            title = ex.get("title") or "Exercise"
            for s in ex.get("sets") or []:
                if s.get("set_type") == "warmup":
                    continue
                e1rm = s.get("e1rm_kg")
                if e1rm is not None:
                    counts[title] += 1
                    if e1rm > best_in_session.get(title, 0.0):
                        best_in_session[title] = float(e1rm)
        for title, val in best_in_session.items():
            e1rm_entries[title].append((d, w["id"], round(val, 1)))

    records: list[dict[str, Any]] = []
    for title, _ in counts.most_common(top_n):
        rec = _build_rec(f"e1rm:{title}", f"{title} (est. 1RM)", e1rm_entries[title])
        if rec:
            records.append(rec)
    vol_rec = _build_rec("session_volume", "Biggest session volume", session_vol_entries)
    if vol_rec:
        records.append(vol_rec)
    return records
