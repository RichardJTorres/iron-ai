"""Strength analytics, lift progression, and cached AI insights routes."""

import json
from datetime import date as date_cls, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from ...dates import local_today
from ...db import memories as mem_crud
from ...db import profiles as prof_crud
from ...db import readiness as readiness_crud
from ...db import settings as settings_crud
from ...db import workouts as workouts_crud
from ...db.engine import get_session
from ...lifting.analytics import (
    compute_exercise_progression,
    compute_muscle_group_sets,
    compute_personal_records,
    compute_rpe_trend,
    compute_weekly_sessions,
    compute_weekly_volume,
    list_trained_exercises,
)
from ...lifting.insights import (
    INSIGHTS_SYSTEM_PROMPT,
    build_insights_prompt,
    build_lifting_digest,
    digest_fingerprint,
    parse_insights_response,
)
from ...lifting.state import build_strength_state
from ...memory_context import memories_section
from ...profile import profile_to_text
from ...readiness import BASELINE_DAYS, PROMPT_WINDOW_DAYS
from ...units import UnitSystem
from ..deps import get_backend, get_units

router = APIRouter()


def _recent_readiness(session: Session, today: date_cls) -> list[dict]:
    start = (today - timedelta(days=BASELINE_DAYS + PROMPT_WINDOW_DAYS)).isoformat()
    end = (today + timedelta(days=1)).isoformat()
    return [r.model_dump() for r in readiness_crud.list_range(session, start, end)]


@router.get("/analytics")
def get_analytics(
    include_secondary: bool = True,
    session: Session = Depends(get_session),
    units: UnitSystem = Depends(get_units),
):
    today = local_today()
    workouts = workouts_crud.get_all_hydrated(session)
    readiness = _recent_readiness(session, today)
    state = build_strength_state(workouts, today, readiness=readiness)
    return {
        "unit_system": units.value,
        "workout_count": len(workouts),
        "weekly_volume": compute_weekly_volume(workouts, today),
        "weekly_sessions": compute_weekly_sessions(workouts, today),
        "muscle_group_sets": compute_muscle_group_sets(
            workouts, today, include_secondary=include_secondary
        ),
        "rpe_trend": compute_rpe_trend(workouts, today),
        "exercises": list_trained_exercises(workouts),
        "records": compute_personal_records(workouts, today, units, top_n=15),
        "state": state.to_dict(),
    }


@router.get("/analytics/exercise")
def get_exercise_analytics(
    key: str = Query(..., min_length=1),
    session: Session = Depends(get_session),
    units: UnitSystem = Depends(get_units),
):
    workouts = workouts_crud.get_all_hydrated(session)
    prog = compute_exercise_progression(workouts, key)
    return {
        "exercise_key": key,
        "exercise": prog["exercise"],
        "primary_muscle_group": prog["primary_muscle_group"],
        "points": prog["points"],
        "unit_system": units.value,
    }


def _insights_cache_key(units: UnitSystem) -> str:
    return f"lifting_insights:{units.value}"


@router.get("/analytics/insights")
def get_insights(
    session: Session = Depends(get_session),
    units: UnitSystem = Depends(get_units),
):
    today = local_today()
    workouts = workouts_crud.get_all_hydrated(session)
    fp = digest_fingerprint(workouts, units, today)
    raw = settings_crud.get(session, _insights_cache_key(units))
    cached = None
    if raw:
        try:
            cached = json.loads(raw)
        except json.JSONDecodeError:
            cached = None

    if cached and cached.get("report"):
        return {
            "report": cached["report"],
            "generated_at": cached.get("generated_at"),
            "stale": cached.get("fingerprint") != fp,
            "workout_count": len(workouts),
        }
    return {
        "report": None,
        "generated_at": None,
        "stale": True,
        "workout_count": len(workouts),
    }


@router.post("/analytics/insights")
def generate_insights(
    force: bool = False,
    session: Session = Depends(get_session),
    units: UnitSystem = Depends(get_units),
    backend=Depends(get_backend),
):
    today = local_today()
    workouts = workouts_crud.get_all_hydrated(session)
    if not workouts:
        raise HTTPException(
            status_code=400, detail="Sync workouts from HEVY before generating insights"
        )
    readiness = _recent_readiness(session, today)
    fp = digest_fingerprint(workouts, units, today)
    cache_key = _insights_cache_key(units)

    if not force:
        raw = settings_crud.get(session, cache_key)
        if raw:
            try:
                cached = json.loads(raw)
                if cached.get("fingerprint") == fp and cached.get("report"):
                    return {
                        "report": cached["report"],
                        "generated_at": cached.get("generated_at"),
                        "stale": False,
                        "cached": True,
                    }
            except json.JSONDecodeError:
                pass

    digest = build_lifting_digest(workouts, units, today, readiness=readiness)
    profile_fields = prof_crud.get_fields(session, "lifting")
    profile_txt = profile_to_text(profile_fields, "lifting", units)
    mem_txt = memories_section([r.model_dump() for r in mem_crud.get_all(session)])
    prompt = build_insights_prompt(digest, units, profile_text=profile_txt, memories_text=mem_txt)

    try:
        raw_reply = backend.stateless_turn(
            INSIGHTS_SYSTEM_PROMPT, prompt, lambda _: None, source="insights"
        )
        report = parse_insights_response(raw_reply, digest)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Insights generation failed: {exc}")

    generated_at = datetime.now(timezone.utc).isoformat()
    settings_crud.set(
        session,
        cache_key,
        json.dumps({"fingerprint": fp, "generated_at": generated_at, "report": report}),
    )
    return {
        "report": report,
        "generated_at": generated_at,
        "stale": False,
        "cached": False,
    }
