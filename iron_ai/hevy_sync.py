"""Bidirectional HEVY sync: workouts (with pagination + deletes), templates, and routines."""

import json
import logging
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import db
from .config import get_settings
from .hevy_analysis import estimate_1rm
from .hevy_client import HevyClient

log = logging.getLogger(__name__)

EVENTS_CURSOR_KEY = "hevy_events_since"
LAST_SYNC_KEY = "last_sync_at"


VALID_SET_TYPES = frozenset({"normal", "warmup", "dropset", "failure"})


def _parse_iso(iso: str | None) -> datetime | None:
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _to_local_date(dt: datetime | None, tz_name: str | None = None) -> str:
    """Convert a UTC HEVY timestamp into the athlete's local YYYY-MM-DD calendar date."""
    if dt is None:
        return ""
    tz_str = (tz_name if tz_name is not None else get_settings().timezone).strip()
    if tz_str:
        try:
            return dt.astimezone(ZoneInfo(tz_str)).strftime("%Y-%m-%d")
        except ZoneInfoNotFoundError:
            log.warning("Unknown TIMEZONE %r; falling back to host local timezone", tz_str)
    return dt.astimezone().strftime("%Y-%m-%d")


def transform_workout(
    w: dict[str, Any], tz_name: str | None = None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Normalize a raw HEVY workout payload into ``(workout_row, exercises_with_sets)``."""
    start = _parse_iso(w.get("start_time"))
    end = _parse_iso(w.get("end_time"))
    duration_s = max(0, int((end - start).total_seconds())) if start and end else None

    total_volume = 0.0
    total_working_sets = 0
    rpes: list[float] = []
    exercises_out: list[dict[str, Any]] = []

    for ex in w.get("exercises") or []:
        sets_out: list[dict[str, Any]] = []
        for s in ex.get("sets") or []:
            set_type = s.get("type") or "normal"
            weight = s.get("weight_kg")
            reps = s.get("reps")
            rpe = s.get("rpe")
            e1rm = None
            if set_type != "warmup":
                total_working_sets += 1
                if weight is not None and reps is not None:
                    total_volume += float(weight) * int(reps)
                    e1rm = estimate_1rm(float(weight), int(reps))
                if rpe is not None:
                    try:
                        rpes.append(float(rpe))
                    except (TypeError, ValueError):
                        pass
            sets_out.append(
                {
                    "set_type": set_type,
                    "weight_kg": float(weight) if weight is not None else None,
                    "reps": int(reps) if reps is not None else None,
                    "distance_m": (
                        float(s["distance_meters"])
                        if s.get("distance_meters") is not None
                        else None
                    ),
                    "duration_s": (
                        int(s["duration_seconds"])
                        if s.get("duration_seconds") is not None
                        else None
                    ),
                    "rpe": float(rpe) if rpe is not None else None,
                    "e1rm_kg": e1rm,
                }
            )
        exercises_out.append(
            {
                "exercise_template_id": ex.get("exercise_template_id"),
                "title": ex.get("title") or "Exercise",
                "notes": ex.get("notes") or None,
                "superset_id": ex.get("superset_id"),
                "sets": sets_out,
            }
        )

    avg_rpe = round(sum(rpes) / len(rpes), 2) if rpes else None
    workout_row = {
        "id": str(w["id"]),
        "title": w.get("title") or "Workout",
        "description": w.get("description") or None,
        "start_time_utc": w.get("start_time"),
        "end_time_utc": w.get("end_time"),
        "local_date": _to_local_date(start, tz_name=tz_name),
        "duration_s": duration_s,
        "total_volume_kg": round(total_volume, 2),
        "total_working_sets": total_working_sets,
        "avg_rpe": avg_rpe,
        "raw_json": json.dumps(w),
    }
    return workout_row, exercises_out


def transform_routine(r: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Normalize a raw HEVY routine payload into ``(routine_row, exercises_with_sets)``."""
    exercises_out: list[dict[str, Any]] = []
    for ex in r.get("exercises") or []:
        sets_out: list[dict[str, Any]] = []
        for s in ex.get("sets") or []:
            rep_range = s.get("rep_range") or {}
            sets_out.append(
                {
                    "set_type": s.get("type") or "normal",
                    "weight_kg": float(s["weight_kg"]) if s.get("weight_kg") is not None else None,
                    "reps": int(s["reps"]) if s.get("reps") is not None else None,
                    "rep_range_start": (
                        int(rep_range["start"]) if rep_range.get("start") is not None else None
                    ),
                    "rep_range_end": (
                        int(rep_range["end"]) if rep_range.get("end") is not None else None
                    ),
                    "duration_s": (
                        int(s["duration_seconds"])
                        if s.get("duration_seconds") is not None
                        else None
                    ),
                    "distance_m": (
                        float(s["distance_meters"])
                        if s.get("distance_meters") is not None
                        else None
                    ),
                    "target_rpe": float(s["rpe"]) if s.get("rpe") is not None else None,
                }
            )
        exercises_out.append(
            {
                "exercise_template_id": str(ex.get("exercise_template_id") or ""),
                "title": ex.get("title") or "Exercise",
                "notes": ex.get("notes") or None,
                "rest_seconds": (
                    int(ex["rest_seconds"]) if ex.get("rest_seconds") is not None else None
                ),
                "superset_id": ex.get("superset_id"),
                "sets": sets_out,
            }
        )

    routine_row = {
        "id": str(r["id"]),
        "folder_id": str(r["folder_id"]) if r.get("folder_id") is not None else None,
        "title": r.get("title") or "Routine",
        "notes": r.get("notes") or None,
        "hevy_updated_at": r.get("updated_at"),
        "raw_json": json.dumps(r),
    }
    return routine_row, exercises_out


def build_hevy_routine_payload(
    spec: dict[str, Any],
    template_map: dict[str, dict],
    *,
    include_folder: bool = True,
) -> dict[str, Any]:
    """Validate and convert an Iron AI routine spec into the exact HEVY v1 API payload.

    Raises ``ValueError`` if required fields are missing or any ``exercise_template_id`` is not
    found in ``template_map``.
    """
    title = (spec.get("title") or "").strip()
    if not title:
        raise ValueError("Routine title is required")
    raw_exercises = spec.get("exercises")
    if not isinstance(raw_exercises, list) or not raw_exercises:
        raise ValueError("Routine must include at least one exercise")

    exercises_payload = []
    for idx, ex in enumerate(raw_exercises, start=1):
        tid = str(ex.get("exercise_template_id") or "").strip()
        if not tid or tid not in template_map:
            raise ValueError(
                f"Exercise {idx}: unknown exercise_template_id {tid!r}. "
                "Use search_exercise_templates to look up a valid HEVY template id."
            )
        raw_sets = ex.get("sets")
        if not isinstance(raw_sets, list) or not raw_sets:
            raise ValueError(
                f"Exercise {idx} ({template_map[tid]['title']}): needs at least one set"
            )
        sets_payload = []
        for s in raw_sets:
            set_type = str(s.get("set_type") or s.get("type") or "normal").strip().lower()
            if set_type not in VALID_SET_TYPES:
                raise ValueError(
                    f"Exercise {idx}: invalid set type {set_type!r}. "
                    f"Must be one of {', '.join(sorted(VALID_SET_TYPES))}."
                )
            set_obj: dict[str, Any] = {
                "type": set_type,
                "weight_kg": float(s["weight_kg"]) if s.get("weight_kg") is not None else None,
                "reps": int(s["reps"]) if s.get("reps") is not None else None,
                "distance_meters": (
                    float(s["distance_m"]) if s.get("distance_m") is not None else None
                ),
                "duration_seconds": (
                    int(s["duration_s"]) if s.get("duration_s") is not None else None
                ),
            }
            if s.get("rep_range_start") is not None or s.get("rep_range_end") is not None:
                set_obj["rep_range"] = {
                    "start": (
                        int(s["rep_range_start"]) if s.get("rep_range_start") is not None else None
                    ),
                    "end": int(s["rep_range_end"]) if s.get("rep_range_end") is not None else None,
                }
            sets_payload.append(set_obj)

        ex_obj: dict[str, Any] = {
            "exercise_template_id": tid,
            "superset_id": ex.get("superset_id"),
            "rest_seconds": (
                int(ex["rest_seconds"]) if ex.get("rest_seconds") is not None else None
            ),
            "notes": ex.get("notes") or "",
            "sets": sets_payload,
        }
        exercises_payload.append(ex_obj)

    payload: dict[str, Any] = {
        "title": title,
        "notes": spec.get("notes") or "",
        "exercises": exercises_payload,
    }
    fid = spec.get("folder_id")
    if include_folder and fid is not None and str(fid).strip() != "":
        try:
            payload["folder_id"] = int(fid)
        except (TypeError, ValueError):
            payload["folder_id"] = str(fid).strip()
    return payload


# ── Sync orchestrators ────────────────────────────────────────────────────────


def sync_exercise_templates(client: HevyClient | None = None) -> int:
    """Page through all HEVY exercise templates and upsert them locally."""
    client = client or HevyClient()
    count = 0
    page = 1
    while True:
        data = client.get_exercise_templates(page=page)
        templates = data.get("exercise_templates") or []
        if not templates:
            break
        for t in templates:
            if t.get("id"):
                db.upsert_exercise_template(t)
                count += 1
        if page >= int(data.get("page_count") or 1):
            break
        page += 1
    log.info("Synced %d HEVY exercise templates", count)
    return count


def sync_workouts(full: bool = False, client: HevyClient | None = None) -> dict[str, int]:
    """Sync workouts from HEVY into normalized local tables.

    - Auto-seeds exercise templates on first sync if the local table is empty.
    - Incremental mode pages through ``/v1/workouts/events?since=<ISO UTC cursor>`` and applies
      both ``updated`` and ``deleted`` events.
    - Full mode pages through ``/v1/workouts``, prunes removed workouts, and refreshes the cursor.
    """
    client = client or HevyClient()
    templates_synced = 0
    if db.get_exercise_template_count() == 0:
        templates_synced = sync_exercise_templates(client=client)

    cursor = db.get_setting(EVENTS_CURSOR_KEY)
    sync_started_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    upserted = 0
    deleted = 0

    if not full and cursor:
        page = 1
        while True:
            data = client.get_workout_events(since=cursor, page=page)
            events = data.get("events") or []
            if not events:
                break
            for ev in events:
                ev_type = (ev.get("type") or "").lower()
                if ev_type == "deleted":
                    wid = ev.get("id") or (ev.get("workout") or {}).get("id")
                    if wid and db.delete_workout(str(wid)):
                        deleted += 1
                else:
                    workout = ev.get("workout")
                    if workout and workout.get("id"):
                        row, exercises = transform_workout(workout)
                        db.upsert_workout(row, exercises)
                        upserted += 1
            if page >= int(data.get("page_count") or 1):
                break
            page += 1
    else:
        seen_ids: set[str] = set()
        page = 1
        while True:
            data = client.get_workouts(page=page)
            workouts = data.get("workouts") or []
            if not workouts:
                break
            for w in workouts:
                if w.get("id"):
                    row, exercises = transform_workout(w)
                    db.upsert_workout(row, exercises)
                    seen_ids.add(row["id"])
                    upserted += 1
            if page >= int(data.get("page_count") or 1):
                break
            page += 1
        deleted = db.prune_missing_workouts(seen_ids)

    db.set_setting(EVENTS_CURSOR_KEY, sync_started_utc)
    db.set_setting(LAST_SYNC_KEY, sync_started_utc)
    return {"upserted": upserted, "deleted": deleted, "templates_synced": templates_synced}


def sync_routines(client: HevyClient | None = None) -> dict[str, int]:
    """Pull all HEVY routine folders and routines and refresh the local cache."""
    client = client or HevyClient()
    folder_ids: set[str] = set()
    page = 1
    while True:
        data = client.get_routine_folders(page=page)
        folders = data.get("routine_folders") or []
        if not folders:
            break
        for f in folders:
            if f.get("id") is not None:
                db.upsert_routine_folder(f)
                folder_ids.add(str(f["id"]))
        if page >= int(data.get("page_count") or 1):
            break
        page += 1
    db.prune_missing_folders(folder_ids)

    routine_ids: set[str] = set()
    page = 1
    while True:
        data = client.get_routines(page=page)
        routines = data.get("routines") or []
        if not routines:
            break
        for r in routines:
            if r.get("id"):
                row, exercises = transform_routine(r)
                db.upsert_routine(row, exercises)
                routine_ids.add(row["id"])
        if page >= int(data.get("page_count") or 1):
            break
        page += 1
    pruned = db.prune_missing_routines(routine_ids)
    return {"folders": len(folder_ids), "routines": len(routine_ids), "pruned": pruned}


def push_routine_to_hevy(
    spec: dict[str, Any],
    routine_id: str | None = None,
    client: HevyClient | None = None,
) -> dict[str, Any]:
    """Validate a routine spec, push it to HEVY (create or update), and cache the response."""
    client = client or HevyClient()
    templates = db.get_exercise_template_map()
    if not templates and client.is_configured:
        sync_exercise_templates(client=client)
        templates = db.get_exercise_template_map()

    payload = build_hevy_routine_payload(spec, templates, include_folder=routine_id is None)
    if routine_id:
        resp = client.update_routine(routine_id, payload)
    else:
        resp = client.create_routine(payload)

    # HEVY returns {"routine": [...] or {...}} depending on endpoint version; normalize both.
    raw_routine = resp.get("routine", resp)
    if isinstance(raw_routine, list):
        raw_routine = raw_routine[0] if raw_routine else {}
    if not raw_routine or not raw_routine.get("id"):
        # Fallback: re-sync routines if response shape omitted the full object
        sync_routines(client=client)
        if routine_id:
            cached = db.get_routine(routine_id)
            if cached:
                return cached
        raise ValueError("HEVY created/updated the routine but returned no routine id")

    # Fill missing titles from our template map before caching
    for ex in raw_routine.get("exercises") or []:
        if not ex.get("title") and ex.get("exercise_template_id") in templates:
            ex["title"] = templates[ex["exercise_template_id"]]["title"]

    row, exercises = transform_routine(raw_routine)
    db.upsert_routine(row, exercises)
    return db.get_routine(row["id"]) or row


def sync_all(full: bool = False, client: HevyClient | None = None) -> dict[str, Any]:
    """Sync workouts (and templates if empty) plus routines from HEVY."""
    client = client or HevyClient()
    w_res = sync_workouts(full=full, client=client)
    r_res = sync_routines(client=client)
    return {
        "workouts_upserted": w_res["upserted"],
        "workouts_deleted": w_res["deleted"],
        "templates_synced": w_res["templates_synced"],
        "routines_synced": r_res["routines"],
        "folders_synced": r_res["folders"],
    }
