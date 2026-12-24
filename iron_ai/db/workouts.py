"""Normalized CRUD for HEVY workouts, exercises, and sets."""

from collections import defaultdict
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlmodel import Session, select

from .exercise_templates import get_template_map
from .models import Workout, WorkoutExercise, WorkoutSet


def upsert_workout(session: Session, workout_data: dict[str, Any], exercises: list[dict]) -> None:
    """Atomically upsert one workout and replace its child exercises/sets.

    Preserves user-authored ``perceived_exertion``, ``user_notes``, and cached deep-dive
    columns on conflict so re-syncing from HEVY never clobbers local annotations.
    """
    values = {
        "id": workout_data["id"],
        "title": workout_data.get("title") or "Workout",
        "description": workout_data.get("description"),
        "start_time_utc": workout_data.get("start_time_utc"),
        "end_time_utc": workout_data.get("end_time_utc"),
        "local_date": workout_data.get("local_date") or "",
        "duration_s": workout_data.get("duration_s"),
        "total_volume_kg": float(workout_data.get("total_volume_kg") or 0.0),
        "total_working_sets": int(workout_data.get("total_working_sets") or 0),
        "avg_rpe": workout_data.get("avg_rpe"),
        "raw_json": workout_data.get("raw_json"),
    }
    stmt = sqlite_insert(Workout).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=["id"],
        set_={
            **{k: v for k, v in values.items() if k != "id"},
            "updated_at": sa.text("datetime('now')"),
        },
    )
    session.execute(stmt)

    # Replace child rows cleanly (cascade deletes old sets).
    session.execute(sa.delete(WorkoutExercise).where(WorkoutExercise.workout_id == values["id"]))
    session.flush()

    for ex_idx, ex in enumerate(exercises):
        ex_row = WorkoutExercise(
            workout_id=values["id"],
            idx=ex_idx,
            exercise_template_id=ex.get("exercise_template_id"),
            title=ex.get("title") or "Exercise",
            notes=ex.get("notes"),
            superset_id=ex.get("superset_id"),
        )
        session.add(ex_row)
        session.flush()
        for set_idx, s in enumerate(ex.get("sets", [])):
            session.add(
                WorkoutSet(
                    workout_exercise_id=ex_row.id,
                    idx=set_idx,
                    set_type=s.get("set_type") or "normal",
                    weight_kg=s.get("weight_kg"),
                    reps=s.get("reps"),
                    distance_m=s.get("distance_m"),
                    duration_s=s.get("duration_s"),
                    rpe=s.get("rpe"),
                    e1rm_kg=s.get("e1rm_kg"),
                )
            )
    session.commit()


def delete_workout(session: Session, workout_id: str) -> bool:
    row = session.get(Workout, workout_id)
    if row is None:
        return False
    session.delete(row)
    session.commit()
    return True


def prune_missing_workouts(session: Session, keep_ids: set[str]) -> int:
    """Remove locally cached workouts that no longer exist in HEVY (used after full sync)."""
    existing = list(session.exec(select(Workout)).all())
    removed = 0
    for w in existing:
        if w.id not in keep_ids:
            session.delete(w)
            removed += 1
    if removed:
        session.commit()
    return removed


def count(session: Session) -> int:
    return int(session.execute(select(sa.func.count()).select_from(Workout)).scalar_one())


def get(session: Session, workout_id: str) -> Workout | None:
    return session.get(Workout, workout_id)


def update_fields(session: Session, workout_id: str, updates: dict[str, Any]) -> bool:
    row = session.get(Workout, workout_id)
    if row is None:
        return False
    for k, v in updates.items():
        setattr(row, k, v)
    session.add(row)
    session.commit()
    return True


def _hydrate(
    session: Session,
    workouts: list[Workout],
    *,
    include_raw: bool = False,
) -> list[dict[str, Any]]:
    """Attach normalized exercises, sets, and resolved muscle-group metadata to workouts."""
    if not workouts:
        return []
    ids = [w.id for w in workouts]
    templates = get_template_map(session)

    ex_rows = list(
        session.exec(
            select(WorkoutExercise)
            .where(WorkoutExercise.workout_id.in_(ids))
            .order_by(WorkoutExercise.workout_id, WorkoutExercise.idx)
        ).all()
    )
    ex_ids = [e.id for e in ex_rows if e.id is not None]
    sets_by_ex: dict[int, list[dict]] = defaultdict(list)
    if ex_ids:
        set_rows = session.exec(
            select(WorkoutSet)
            .where(WorkoutSet.workout_exercise_id.in_(ex_ids))
            .order_by(WorkoutSet.workout_exercise_id, WorkoutSet.idx)
        ).all()
        for s in set_rows:
            sets_by_ex[s.workout_exercise_id].append(
                {
                    "id": s.id,
                    "idx": s.idx,
                    "set_type": s.set_type,
                    "weight_kg": s.weight_kg,
                    "reps": s.reps,
                    "distance_m": s.distance_m,
                    "duration_s": s.duration_s,
                    "rpe": s.rpe,
                    "e1rm_kg": s.e1rm_kg,
                }
            )

    ex_by_workout: dict[str, list[dict]] = defaultdict(list)
    for e in ex_rows:
        tmpl = templates.get(e.exercise_template_id or "")
        ex_by_workout[e.workout_id].append(
            {
                "id": e.id,
                "idx": e.idx,
                "exercise_template_id": e.exercise_template_id,
                "title": e.title,
                "notes": e.notes,
                "superset_id": e.superset_id,
                "primary_muscle_group": tmpl["primary_muscle_group"] if tmpl else None,
                "secondary_muscle_groups": tmpl["secondary_muscle_groups"] if tmpl else [],
                "exercise_type": tmpl["type"] if tmpl else None,
                "equipment": tmpl["equipment"] if tmpl else None,
                "sets": sets_by_ex.get(e.id or -1, []),
            }
        )

    exclude = set() if include_raw else {"raw_json"}
    out = []
    for w in workouts:
        d = w.model_dump(exclude=exclude)
        d["exercises"] = ex_by_workout.get(w.id, [])
        # Collect distinct primary muscle groups in order of appearance
        seen: list[str] = []
        for ex in d["exercises"]:
            m = ex.get("primary_muscle_group")
            if m and m not in seen:
                seen.append(m)
        d["primary_muscles"] = seen
        out.append(d)
    return out


def get_all_hydrated(session: Session, limit: int | None = None) -> list[dict[str, Any]]:
    """Return all workouts newest-first with exercises, sets, and muscle groups hydrated."""
    stmt = select(Workout).order_by(Workout.local_date.desc(), Workout.start_time_utc.desc())
    if limit is not None:
        stmt = stmt.limit(limit)
    rows = list(session.exec(stmt).all())
    return _hydrate(session, rows)


def get_hydrated(session: Session, workout_id: str) -> dict[str, Any] | None:
    row = session.get(Workout, workout_id)
    if row is None:
        return None
    return _hydrate(session, [row])[0]
