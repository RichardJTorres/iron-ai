"""HEVY sync and connection status routes."""

from fastapi import APIRouter, HTTPException, Request

from ... import db
from ...config import get_settings
from ...hevy_client import HevyAPIError, HevyAuthError, HevyConfigError, HevyRateLimitError
from ...hevy_sync import sync_all, sync_exercise_templates, sync_routines, sync_workouts
from ..deps import init_backend

router = APIRouter()


def _map_hevy_error(exc: Exception) -> HTTPException:
    if isinstance(exc, (HevyConfigError, HevyAuthError)):
        return HTTPException(status_code=503, detail=str(exc))
    if isinstance(exc, HevyRateLimitError):
        return HTTPException(status_code=429, detail=str(exc))
    if isinstance(exc, HevyAPIError):
        return HTTPException(status_code=502, detail=str(exc))
    return HTTPException(status_code=502, detail=str(exc))


@router.get("/hevy/status")
def hevy_status():
    """Return HEVY configuration status and local sync counts."""
    settings = get_settings()
    return {
        "configured": bool(settings.hevy_api_key.strip()),
        "workout_count": db.get_workout_count(),
        "template_count": db.get_exercise_template_count(),
        "routine_count": db.get_routine_count(),
        "last_sync_at": db.get_setting("last_sync_at"),
    }


@router.post("/sync")
def run_sync(request: Request, full: bool = False):
    """Sync HEVY workouts, routines, and exercise templates."""
    try:
        result = sync_all(full=full)
    except Exception as exc:
        raise _map_hevy_error(exc)
    if (
        result.get("workouts_upserted")
        or result.get("workouts_deleted")
        or result.get("routines_synced")
    ):
        init_backend(request.app)
    return result


@router.post("/hevy/sync")
def hevy_workouts_sync(request: Request, full: bool = False):
    """Sync HEVY workouts only (incremental by default)."""
    try:
        result = sync_workouts(full=full)
    except Exception as exc:
        raise _map_hevy_error(exc)
    if result.get("upserted") or result.get("deleted"):
        init_backend(request.app)
    return result


@router.post("/hevy/templates/sync")
def hevy_templates_sync():
    """Refresh the cached HEVY exercise template catalog."""
    try:
        synced = sync_exercise_templates()
    except Exception as exc:
        raise _map_hevy_error(exc)
    return {"templates_synced": synced, "templates_total": db.get_exercise_template_count()}


@router.post("/hevy/routines/sync")
def hevy_routines_sync(request: Request):
    """Refresh cached HEVY routine folders and routines."""
    try:
        result = sync_routines()
    except Exception as exc:
        raise _map_hevy_error(exc)
    init_backend(request.app)
    return result
