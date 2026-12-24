"""Database package for Iron AI."""

from contextlib import contextmanager

from sqlmodel import Session

from . import conversations as _conv
from . import exercise_templates as _tmpl
from . import memories as _mem
from . import profiles as _prof
from . import readiness as _readiness
from . import routines as _routines
from . import settings as _sett
from . import workouts as _workouts
from .engine import DB_PATH, get_engine, get_session, init_db, reset_engine
from .models import (
    ChatTurn,
    ChatTurnMutation,
    Conversation,
    DailyReadiness,
    ExerciseTemplate,
    LlmUsage,
    Memory,
    Profile,
    Routine,
    RoutineExercise,
    RoutineFolder,
    RoutineSet,
    Setting,
    Workout,
    WorkoutExercise,
    WorkoutSet,
)

_get_engine = get_engine
_reset_engine = reset_engine

__all__ = [
    "DB_PATH",
    "get_engine",
    "get_session",
    "init_db",
    "reset_engine",
    "ChatTurn",
    "ChatTurnMutation",
    "Conversation",
    "DailyReadiness",
    "ExerciseTemplate",
    "LlmUsage",
    "Memory",
    "Profile",
    "Routine",
    "RoutineExercise",
    "RoutineFolder",
    "RoutineSet",
    "Setting",
    "Workout",
    "WorkoutExercise",
    "WorkoutSet",
    "upsert_workout",
    "delete_workout",
    "prune_missing_workouts",
    "get_all_workouts",
    "get_workout",
    "get_workout_count",
    "update_workout_fields",
    "upsert_exercise_template",
    "get_exercise_template",
    "get_exercise_template_map",
    "get_exercise_template_count",
    "search_exercise_templates",
    "upsert_routine_folder",
    "upsert_routine",
    "prune_missing_routines",
    "prune_missing_folders",
    "get_all_routines",
    "get_routine",
    "get_routine_folders",
    "get_routine_count",
    "get_profile_fields",
    "get_setting",
    "set_setting",
    "get_unit_system",
    "save_message",
    "get_recent_messages",
    "log_mutation",
    "get_messages_before",
    "get_message_count",
    "search_messages",
    "save_memory",
    "get_all_memories",
    "get_readiness",
    "get_readiness_range",
    "upsert_readiness",
    "delete_readiness",
]


@contextmanager
def _session():
    with Session(get_engine()) as s:
        yield s


# ── Workouts ──────────────────────────────────────────────────────────────────


def upsert_workout(workout_data: dict, exercises: list[dict]) -> None:
    with _session() as s:
        _workouts.upsert_workout(s, workout_data, exercises)


def delete_workout(workout_id: str) -> bool:
    with _session() as s:
        return _workouts.delete_workout(s, workout_id)


def prune_missing_workouts(keep_ids: set[str]) -> int:
    with _session() as s:
        return _workouts.prune_missing_workouts(s, keep_ids)


def get_all_workouts(limit: int | None = None) -> list[dict]:
    with _session() as s:
        return _workouts.get_all_hydrated(s, limit=limit)


def get_workout(workout_id: str) -> dict | None:
    with _session() as s:
        return _workouts.get_hydrated(s, workout_id)


def get_workout_count() -> int:
    with _session() as s:
        return _workouts.count(s)


def update_workout_fields(workout_id: str, updates: dict) -> bool:
    with _session() as s:
        return _workouts.update_fields(s, workout_id, updates)


# ── Exercise templates ────────────────────────────────────────────────────────


def upsert_exercise_template(template: dict) -> None:
    with _session() as s:
        _tmpl.upsert(s, template)
        s.commit()


def get_exercise_template(template_id: str) -> dict | None:
    with _session() as s:
        return _tmpl.get_template_map(s).get(template_id)


def get_exercise_template_map() -> dict[str, dict]:
    with _session() as s:
        return _tmpl.get_template_map(s)


def get_exercise_template_count() -> int:
    with _session() as s:
        return _tmpl.count(s)


def search_exercise_templates(
    query: str = "", muscle_group: str | None = None, limit: int = 25
) -> list[dict]:
    with _session() as s:
        return _tmpl.search(s, query=query, muscle_group=muscle_group, limit=limit)


# ── Routines ──────────────────────────────────────────────────────────────────


def upsert_routine_folder(folder: dict) -> None:
    with _session() as s:
        _routines.upsert_folder(s, folder)
        s.commit()


def upsert_routine(routine_data: dict, exercises: list[dict]) -> None:
    with _session() as s:
        _routines.upsert_routine(s, routine_data, exercises)


def prune_missing_routines(keep_ids: set[str]) -> int:
    with _session() as s:
        return _routines.prune_missing_routines(s, keep_ids)


def prune_missing_folders(keep_ids: set[str]) -> int:
    with _session() as s:
        return _routines.prune_missing_folders(s, keep_ids)


def get_all_routines() -> list[dict]:
    with _session() as s:
        return _routines.get_all_hydrated(s)


def get_routine(routine_id: str) -> dict | None:
    with _session() as s:
        return _routines.get_hydrated(s, routine_id)


def get_routine_folders() -> list[dict]:
    with _session() as s:
        return _routines.list_folders(s)


def get_routine_count() -> int:
    with _session() as s:
        return _routines.count(s)


# ── Profiles ──────────────────────────────────────────────────────────────────


def get_profile_fields(mode: str | None = None) -> dict | None:
    with _session() as s:
        return _prof.get_fields(s, mode)


# ── Settings ──────────────────────────────────────────────────────────────────


def get_setting(key: str, default: str | None = None) -> str | None:
    with _session() as s:
        return _sett.get(s, key, default)


def set_setting(key: str, value: str) -> None:
    with _session() as s:
        _sett.set(s, key, value)


def get_unit_system():
    with _session() as s:
        return _sett.get_unit_system(s)


# ── Conversations ─────────────────────────────────────────────────────────────


def save_message(role: str, content: str, mode: str = "lifting", model: str | None = None) -> None:
    with _session() as s:
        _conv.save(s, role, content, mode, model)


def log_mutation(turn_id: int | None, kind: str, state: str, payload: dict) -> None:
    from . import mutations

    with _session() as s:
        mutations.log_now(s, turn_id, kind, state, payload)


def get_recent_messages(n: int = 40, mode: str | None = None) -> list[dict]:
    with _session() as s:
        return [r.model_dump() for r in _conv.get_recent(s, n, mode)]


def get_messages_before(before_id: int, limit: int = 40, mode: str | None = None) -> list[dict]:
    with _session() as s:
        return [r.model_dump() for r in _conv.get_before(s, before_id, limit, mode)]


def get_message_count(mode: str | None = None) -> int:
    with _session() as s:
        return _conv.count(s, mode)


def search_messages(query: str, limit: int = 20, mode: str | None = None) -> list[dict]:
    with _session() as s:
        return [r.model_dump() for r in _conv.search(s, query, limit, mode)]


# ── Memories ──────────────────────────────────────────────────────────────────


def save_memory(category: str, content: str, **metadata) -> str:
    with _session() as s:
        return _mem.save(s, category, content, **metadata)


def get_all_memories() -> list[dict]:
    with _session() as s:
        return [r.model_dump() for r in _mem.get_all(s)]


# ── Daily readiness ───────────────────────────────────────────────────────────


def get_readiness(day: str) -> dict | None:
    with _session() as s:
        row = _readiness.get(s, day)
        return row.model_dump() if row else None


def get_readiness_range(start_date: str | None = None, end_date: str | None = None) -> list[dict]:
    with _session() as s:
        return [r.model_dump() for r in _readiness.list_range(s, start_date, end_date)]


def upsert_readiness(day: str, fields: dict) -> dict:
    with _session() as s:
        return _readiness.upsert(s, day, fields).model_dump()


def delete_readiness(day: str) -> bool:
    with _session() as s:
        return _readiness.delete(s, day)
