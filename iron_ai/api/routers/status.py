"""Status route."""

from fastapi import APIRouter, Depends, Request

from ... import db
from ...config import get_settings
from ..deps import get_backend

router = APIRouter()


@router.get("/status")
def status(request: Request, backend=Depends(get_backend)):
    return {
        "backend": backend.label,
        "workouts": db.get_workout_count(),
        "routines": db.get_routine_count(),
        "templates": db.get_exercise_template_count(),
        "memories": len(db.get_all_memories()),
        "hevy_configured": bool(get_settings().hevy_api_key.strip()),
        "mode": request.app.state.mode,
        "supports_attachments": backend.supports_attachments,
        "last_sync_at": db.get_setting("last_sync_at"),
    }
