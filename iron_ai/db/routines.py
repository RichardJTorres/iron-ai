"""Normalized CRUD for HEVY routine folders and routines."""

from collections import defaultdict
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlmodel import Session, select

from .exercise_templates import get_template_map
from .models import Routine, RoutineExercise, RoutineFolder, RoutineSet


def upsert_folder(session: Session, folder: dict[str, Any]) -> None:
    values = {
        "id": str(folder["id"]),
        "title": folder.get("title") or "Folder",
        "idx": int(folder.get("index", folder.get("idx", 0)) or 0),
    }
    stmt = sqlite_insert(RoutineFolder).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=["id"],
        set_={
            "title": values["title"],
            "idx": values["idx"],
            "updated_at": sa.text("datetime('now')"),
        },
    )
    session.execute(stmt)


def upsert_routine(session: Session, routine_data: dict[str, Any], exercises: list[dict]) -> None:
    """Atomically upsert a routine and replace its child exercises and sets."""
    values = {
        "id": str(routine_data["id"]),
        "folder_id": (
            str(routine_data["folder_id"]) if routine_data.get("folder_id") is not None else None
        ),
        "title": routine_data.get("title") or "Routine",
        "notes": routine_data.get("notes"),
        "hevy_updated_at": routine_data.get("hevy_updated_at"),
        "raw_json": routine_data.get("raw_json"),
    }
    stmt = sqlite_insert(Routine).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=["id"],
        set_={
            **{k: v for k, v in values.items() if k != "id"},
            "updated_at": sa.text("datetime('now')"),
        },
    )
    session.execute(stmt)

    session.execute(sa.delete(RoutineExercise).where(RoutineExercise.routine_id == values["id"]))
    session.flush()

    for ex_idx, ex in enumerate(exercises):
        ex_row = RoutineExercise(
            routine_id=values["id"],
            idx=ex_idx,
            exercise_template_id=str(ex["exercise_template_id"]),
            title=ex.get("title") or "Exercise",
            notes=ex.get("notes"),
            rest_seconds=ex.get("rest_seconds"),
            superset_id=ex.get("superset_id"),
        )
        session.add(ex_row)
        session.flush()
        for set_idx, s in enumerate(ex.get("sets", [])):
            session.add(
                RoutineSet(
                    routine_exercise_id=ex_row.id,
                    idx=set_idx,
                    set_type=s.get("set_type") or s.get("type") or "normal",
                    weight_kg=s.get("weight_kg"),
                    reps=s.get("reps"),
                    rep_range_start=s.get("rep_range_start"),
                    rep_range_end=s.get("rep_range_end"),
                    duration_s=s.get("duration_s"),
                    distance_m=s.get("distance_m"),
                    target_rpe=s.get("target_rpe"),
                )
            )
    session.commit()


def prune_missing_routines(session: Session, keep_ids: set[str]) -> int:
    """Remove locally cached routines that no longer exist in HEVY."""
    existing = list(session.exec(select(Routine)).all())
    removed = 0
    for r in existing:
        if r.id not in keep_ids:
            session.delete(r)
            removed += 1
    if removed:
        session.commit()
    return removed


def prune_missing_folders(session: Session, keep_ids: set[str]) -> int:
    existing = list(session.exec(select(RoutineFolder)).all())
    removed = 0
    for f in existing:
        if f.id not in keep_ids:
            session.delete(f)
            removed += 1
    if removed:
        session.commit()
    return removed


def count(session: Session) -> int:
    return int(session.execute(select(sa.func.count()).select_from(Routine)).scalar_one())


def list_folders(session: Session) -> list[dict[str, Any]]:
    rows = session.exec(
        select(RoutineFolder).order_by(RoutineFolder.idx, RoutineFolder.title)
    ).all()
    return [{"id": r.id, "title": r.title, "idx": r.idx} for r in rows]


def _hydrate(session: Session, routines: list[Routine]) -> list[dict[str, Any]]:
    if not routines:
        return []
    ids = [r.id for r in routines]
    templates = get_template_map(session)
    folders = {f["id"]: f["title"] for f in list_folders(session)}

    ex_rows = list(
        session.exec(
            select(RoutineExercise)
            .where(RoutineExercise.routine_id.in_(ids))
            .order_by(RoutineExercise.routine_id, RoutineExercise.idx)
        ).all()
    )
    ex_ids = [e.id for e in ex_rows if e.id is not None]
    sets_by_ex: dict[int, list[dict]] = defaultdict(list)
    if ex_ids:
        for s in session.exec(
            select(RoutineSet)
            .where(RoutineSet.routine_exercise_id.in_(ex_ids))
            .order_by(RoutineSet.routine_exercise_id, RoutineSet.idx)
        ).all():
            sets_by_ex[s.routine_exercise_id].append(
                {
                    "id": s.id,
                    "idx": s.idx,
                    "set_type": s.set_type,
                    "weight_kg": s.weight_kg,
                    "reps": s.reps,
                    "rep_range_start": s.rep_range_start,
                    "rep_range_end": s.rep_range_end,
                    "duration_s": s.duration_s,
                    "distance_m": s.distance_m,
                    "target_rpe": s.target_rpe,
                }
            )

    ex_by_routine: dict[str, list[dict]] = defaultdict(list)
    for e in ex_rows:
        tmpl = templates.get(e.exercise_template_id)
        ex_by_routine[e.routine_id].append(
            {
                "id": e.id,
                "idx": e.idx,
                "exercise_template_id": e.exercise_template_id,
                "title": e.title or (tmpl["title"] if tmpl else "Exercise"),
                "notes": e.notes,
                "rest_seconds": e.rest_seconds,
                "superset_id": e.superset_id,
                "primary_muscle_group": tmpl["primary_muscle_group"] if tmpl else None,
                "secondary_muscle_groups": tmpl["secondary_muscle_groups"] if tmpl else [],
                "sets": sets_by_ex.get(e.id or -1, []),
            }
        )

    out = []
    for r in routines:
        d = r.model_dump(exclude={"raw_json"})
        d["folder_title"] = folders.get(r.folder_id or "") if r.folder_id else None
        d["exercises"] = ex_by_routine.get(r.id, [])
        out.append(d)
    return out


def get_all_hydrated(session: Session) -> list[dict[str, Any]]:
    rows = list(session.exec(select(Routine).order_by(Routine.title)).all())
    return _hydrate(session, rows)


def get_hydrated(session: Session, routine_id: str) -> dict[str, Any] | None:
    row = session.get(Routine, routine_id)
    if row is None:
        return None
    return _hydrate(session, [row])[0]
