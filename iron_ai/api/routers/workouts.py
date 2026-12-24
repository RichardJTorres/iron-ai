"""Workout history, notes/RPE, and single-session strength deep-dive routes."""

from datetime import date as date_cls, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from ...dates import local_today
from ...db import memories as mem_crud
from ...db import profiles as prof_crud
from ...db import readiness as readiness_crud
from ...db import settings as settings_crud
from ...db import workouts as workouts_crud
from ...db.engine import get_session
from ...hevy_analysis import build_deep_dive_content, format_workout_summary
from ...lifting.analytics import compute_personal_records
from ...memory_context import memories_section
from ...profile import profile_to_text
from ...readiness import BASELINE_DAYS, compute_baselines, render_day_readiness
from ...units import UnitSystem
from ..deps import get_backend, get_units

router = APIRouter()


class WorkoutNotesBody(BaseModel):
    user_notes: str | None = Field(default=None, max_length=4000)
    perceived_exertion: float | None = Field(default=None, ge=1, le=10)


def _enrich_workout(w: dict, units: UnitSystem, pr_workout_ids: set[str] | None = None) -> dict:
    return {
        **w,
        "summary": format_workout_summary(w, units, max_exercises=6),
        "has_deep_dive": bool(w.get("deep_dive_report")),
        "is_pr_session": bool(pr_workout_ids and w.get("id") in pr_workout_ids),
    }


@router.get("/workouts")
def list_workouts(
    session: Session = Depends(get_session),
    units: UnitSystem = Depends(get_units),
):
    rows = workouts_crud.get_all_hydrated(session)
    records = compute_personal_records(rows, local_today(), units, top_n=40)
    pr_ids = {r["workout_id"] for r in records if r.get("workout_id")}
    return {
        "workouts": [_enrich_workout(w, units, pr_ids) for w in rows],
        "unit_system": units.value,
    }


@router.get("/workouts/{workout_id}")
def get_workout(
    workout_id: str,
    session: Session = Depends(get_session),
    units: UnitSystem = Depends(get_units),
):
    w = workouts_crud.get_hydrated(session, workout_id)
    if w is None:
        raise HTTPException(status_code=404, detail="Workout not found")
    return _enrich_workout(w, units)


@router.patch("/workouts/{workout_id}/notes")
def update_workout_notes(
    workout_id: str,
    body: WorkoutNotesBody,
    session: Session = Depends(get_session),
    units: UnitSystem = Depends(get_units),
):
    w = workouts_crud.get_hydrated(session, workout_id)
    if w is None:
        raise HTTPException(status_code=404, detail="Workout not found")
    notes = body.user_notes.strip() if isinstance(body.user_notes, str) else None
    if notes == "":
        notes = None
    workouts_crud.update_fields(
        session,
        workout_id,
        {"user_notes": notes, "perceived_exertion": body.perceived_exertion},
    )
    updated = workouts_crud.get_hydrated(session, workout_id)
    return _enrich_workout(updated, units)


@router.post("/workouts/{workout_id}/deep-dive")
def workout_deep_dive(
    workout_id: str,
    force: bool = False,
    session: Session = Depends(get_session),
    backend=Depends(get_backend),
):
    """Generate (or return cached) single-session strength deep-dive analysis."""
    w = workouts_crud.get_hydrated(session, workout_id)
    if w is None:
        raise HTTPException(status_code=404, detail="Workout not found")
    if w.get("deep_dive_report") and not force:
        return {
            "report": w["deep_dive_report"],
            "completed_at": w.get("deep_dive_completed_at"),
            "model": w.get("deep_dive_model"),
            "cached": True,
        }

    units = settings_crud.get_unit_system(session)
    try:
        system_prompt, user_content = build_deep_dive_content(w, units)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Enrich with athlete profile, memories, and that day's readiness
    extras: list[str] = []
    profile_fields = prof_crud.get_fields(session, "lifting")
    profile_txt = profile_to_text(profile_fields, "lifting", units)
    if profile_txt:
        extras.append(profile_txt)
    mem_txt = memories_section([r.model_dump() for r in mem_crud.get_all(session)])
    if mem_txt:
        extras.append(mem_txt)
    if w.get("local_date"):
        try:
            when = date_cls.fromisoformat(str(w["local_date"])[:10])
            day_row = readiness_crud.get(session, when.isoformat())
            if day_row is not None:
                start = (when - timedelta(days=BASELINE_DAYS - 1)).isoformat()
                hist = [
                    r.model_dump()
                    for r in readiness_crud.list_range(session, start, when.isoformat())
                ]
                r_txt = render_day_readiness(day_row.model_dump(), compute_baselines(hist, when))
                if r_txt:
                    extras.append(r_txt)
        except ValueError:
            pass

    if extras:
        user_content = user_content + "\n\n## Athlete Context\n" + "\n\n".join(extras)

    try:
        report = backend.stateless_turn(
            system_prompt, user_content, lambda _: None, source="deep_dive"
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Deep dive failed: {exc}")

    completed_at = datetime.now(timezone.utc).isoformat()
    workouts_crud.update_fields(
        session,
        workout_id,
        {
            "deep_dive_report": report,
            "deep_dive_completed_at": completed_at,
            "deep_dive_model": backend.label,
        },
    )
    return {"report": report, "completed_at": completed_at, "model": backend.label, "cached": False}
