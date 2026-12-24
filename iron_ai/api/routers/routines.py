"""HEVY routines and exercise template routes (read + bidirectional push)."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlmodel import Session

from ...db import exercise_templates as tpl_crud
from ...db import routines as routines_crud
from ...db.engine import get_session
from ...hevy_client import HevyAPIError, HevyAuthError, HevyConfigError, HevyRateLimitError
from ...hevy_sync import push_routine_to_hevy, sync_routines

router = APIRouter()


class RoutineSetBody(BaseModel):
    set_type: str = "normal"
    weight_kg: float | None = None
    reps: int | None = None
    rep_range_start: int | None = None
    rep_range_end: int | None = None
    duration_s: int | None = None
    distance_m: float | None = None


class RoutineExerciseBody(BaseModel):
    exercise_template_id: str = Field(min_length=1)
    superset_id: int | None = None
    rest_seconds: int | None = None
    notes: str | None = None
    sets: list[RoutineSetBody] = Field(min_length=1)


class RoutineUpsertBody(BaseModel):
    title: str = Field(min_length=1)
    folder_id: str | int | None = None
    notes: str | None = ""
    exercises: list[RoutineExerciseBody] = Field(min_length=1)


def _handle_hevy_error(exc: Exception) -> HTTPException:
    if isinstance(exc, (HevyConfigError, HevyAuthError)):
        return HTTPException(status_code=503, detail=str(exc))
    if isinstance(exc, HevyRateLimitError):
        return HTTPException(status_code=429, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, HevyAPIError):
        return HTTPException(status_code=502, detail=str(exc))
    return HTTPException(status_code=502, detail=str(exc))


@router.get("/routines")
def list_routines(session: Session = Depends(get_session)) -> dict[str, Any]:
    return {
        "folders": routines_crud.list_folders(session),
        "routines": routines_crud.get_all_hydrated(session),
    }


@router.get("/routines/{routine_id}")
def get_routine(routine_id: str, session: Session = Depends(get_session)):
    r = routines_crud.get_hydrated(session, routine_id)
    if r is None:
        raise HTTPException(status_code=404, detail="Routine not found")
    return r


@router.post("/routines")
def create_routine(body: RoutineUpsertBody):
    """Create a new routine in HEVY and cache it locally."""
    try:
        saved = push_routine_to_hevy(body.model_dump(), routine_id=None)
    except Exception as exc:
        raise _handle_hevy_error(exc)
    return saved


@router.put("/routines/{routine_id}")
def update_routine(routine_id: str, body: RoutineUpsertBody):
    """Update an existing routine in HEVY and refresh the local cache."""
    try:
        saved = push_routine_to_hevy(body.model_dump(), routine_id=routine_id)
    except Exception as exc:
        raise _handle_hevy_error(exc)
    return saved


@router.post("/routines/sync")
def sync_routines_route():
    """Pull the latest folders and routines from HEVY."""
    try:
        return sync_routines()
    except Exception as exc:
        raise _handle_hevy_error(exc)


@router.get("/exercise-templates")
def search_templates(
    q: str = "",
    muscle_group: str = "",
    limit: int = Query(default=50, ge=1, le=200),
    session: Session = Depends(get_session),
):
    results = tpl_crud.search(session, query=q, muscle_group=muscle_group, limit=limit)
    return {"templates": results, "total": tpl_crud.count(session)}
