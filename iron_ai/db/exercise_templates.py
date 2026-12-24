"""CRUD for cached HEVY exercise templates."""

import json

import sqlalchemy as sa
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlmodel import Session, select

from .models import ExerciseTemplate


def upsert(session: Session, template: dict) -> None:
    """Insert or update a template row from a HEVY API payload (without committing)."""
    secondary = template.get("secondary_muscle_groups")
    if isinstance(secondary, list):
        secondary_json = json.dumps(secondary)
    elif isinstance(secondary, str):
        secondary_json = secondary
    else:
        secondary_json = None

    values = {
        "id": str(template["id"]),
        "title": template.get("title") or "",
        "type": template.get("type"),
        "primary_muscle_group": template.get("primary_muscle_group"),
        "secondary_muscle_groups_json": secondary_json,
        "equipment": template.get("equipment"),
        "is_custom": bool(template.get("is_custom", False)),
    }
    stmt = sqlite_insert(ExerciseTemplate).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=["id"],
        set_={
            **{k: v for k, v in values.items() if k != "id"},
            "updated_at": sa.text("datetime('now')"),
        },
    )
    session.execute(stmt)


def get(session: Session, template_id: str) -> ExerciseTemplate | None:
    return session.get(ExerciseTemplate, template_id)


def get_all(session: Session) -> list[ExerciseTemplate]:
    return list(session.exec(select(ExerciseTemplate).order_by(ExerciseTemplate.title)).all())


def count(session: Session) -> int:
    return int(session.execute(select(sa.func.count()).select_from(ExerciseTemplate)).scalar_one())


def get_template_map(session: Session) -> dict[str, dict]:
    """Return ``{template_id: {id, title, type, primary_muscle_group, secondary_muscle_groups, equipment}}``."""
    out: dict[str, dict] = {}
    for t in get_all(session):
        try:
            sec = json.loads(t.secondary_muscle_groups_json or "[]")
            if not isinstance(sec, list):
                sec = []
        except (ValueError, TypeError):
            sec = []
        out[t.id] = {
            "id": t.id,
            "title": t.title,
            "type": t.type,
            "primary_muscle_group": t.primary_muscle_group,
            "secondary_muscle_groups": sec,
            "equipment": t.equipment,
            "is_custom": t.is_custom,
        }
    return out


def search(
    session: Session, query: str = "", muscle_group: str | None = None, limit: int = 25
) -> list[dict]:
    """Search cached exercise templates by title substring and/or muscle group."""
    q = query.strip().lower()
    m = (muscle_group or "").strip().lower()
    matches = []
    for t in get_template_map(session).values():
        if q and q not in (t["title"] or "").lower():
            continue
        if m:
            primary = (t["primary_muscle_group"] or "").lower()
            secondaries = [str(s).lower() for s in t["secondary_muscle_groups"]]
            if m != primary and m not in secondaries:
                continue
        matches.append(t)
    matches.sort(key=lambda t: (not (q and t["title"].lower().startswith(q)), t["title"].lower()))
    return matches[:limit]
