"""Shared pytest fixtures for Iron AI tests."""

import pytest

from iron_ai import db
from iron_ai.db import engine as db_engine


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    """Redirect DB_PATH to a temp SQLite DB and initialize the Iron AI schema."""
    db_file = tmp_path / "iron_test.db"
    monkeypatch.setattr(db, "DB_PATH", db_file)
    monkeypatch.setattr(db_engine, "DB_PATH", db_file)
    db.init_db()
    return db_file


@pytest.fixture
def sample_templates():
    """HEVY exercise template dicts covering push, pull, and legs."""
    return [
        {
            "id": "tpl-bench",
            "title": "Bench Press (Barbell)",
            "type": "weight_reps",
            "equipment": "barbell",
            "primary_muscle_group": "chest",
            "secondary_muscle_groups": ["triceps", "shoulders"],
            "is_custom": False,
        },
        {
            "id": "tpl-row",
            "title": "Bent Over Row (Barbell)",
            "type": "weight_reps",
            "equipment": "barbell",
            "primary_muscle_group": "upper_back",
            "secondary_muscle_groups": ["lats", "biceps"],
            "is_custom": False,
        },
        {
            "id": "tpl-squat",
            "title": "Squat (Barbell)",
            "type": "weight_reps",
            "equipment": "barbell",
            "primary_muscle_group": "quadriceps",
            "secondary_muscle_groups": ["glutes", "hamstrings"],
            "is_custom": False,
        },
        {
            "id": "tpl-rdl",
            "title": "Romanian Deadlift (Barbell)",
            "type": "weight_reps",
            "equipment": "barbell",
            "primary_muscle_group": "hamstrings",
            "secondary_muscle_groups": ["glutes", "lower_back"],
            "is_custom": False,
        },
    ]


@pytest.fixture
def sample_hevy_workout():
    """A realistic HEVY v1 API workout payload."""
    return {
        "id": "wk-uuid-001",
        "title": "Upper Body A",
        "description": "Felt strong on bench",
        "start_time": "2026-04-10T18:00:00Z",
        "end_time": "2026-04-10T19:05:00Z",
        "exercises": [
            {
                "index": 0,
                "title": "Bench Press (Barbell)",
                "exercise_template_id": "tpl-bench",
                "notes": "Paused reps",
                "superset_id": None,
                "sets": [
                    {"type": "warmup", "weight_kg": 60.0, "reps": 8, "rpe": None},
                    {"type": "normal", "weight_kg": 100.0, "reps": 5, "rpe": 8.0},
                    {"type": "normal", "weight_kg": 100.0, "reps": 5, "rpe": 8.5},
                    {"type": "normal", "weight_kg": 110.0, "reps": 1, "rpe": 9.0},
                ],
            },
            {
                "index": 1,
                "title": "Bent Over Row (Barbell)",
                "exercise_template_id": "tpl-row",
                "notes": None,
                "superset_id": None,
                "sets": [
                    {"type": "normal", "weight_kg": 80.0, "reps": 8, "rpe": 8.0},
                    {"type": "normal", "weight_kg": 80.0, "reps": 8, "rpe": 8.5},
                ],
            },
        ],
    }


@pytest.fixture
def sample_hevy_routine():
    """A realistic HEVY v1 API routine payload."""
    return {
        "id": "rt-uuid-001",
        "folder_id": 42,
        "title": "Upper Body A",
        "notes": "Focus on controlled eccentric",
        "updated_at": "2026-04-09T12:00:00Z",
        "exercises": [
            {
                "index": 0,
                "title": "Bench Press (Barbell)",
                "exercise_template_id": "tpl-bench",
                "rest_seconds": 180,
                "superset_id": None,
                "notes": "Pause on chest",
                "sets": [
                    {"type": "warmup", "weight_kg": 60.0, "reps": 8},
                    {"type": "normal", "weight_kg": 100.0, "rep_range": {"start": 5, "end": 8}},
                    {"type": "normal", "weight_kg": 100.0, "rep_range": {"start": 5, "end": 8}},
                ],
            },
            {
                "index": 1,
                "title": "Bent Over Row (Barbell)",
                "exercise_template_id": "tpl-row",
                "rest_seconds": 120,
                "superset_id": None,
                "notes": "",
                "sets": [
                    {"type": "normal", "weight_kg": 80.0, "reps": 8},
                    {"type": "normal", "weight_kg": 80.0, "reps": 8},
                ],
            },
        ],
    }


@pytest.fixture(autouse=True)
def _fresh_model_profiles():
    from iron_ai.backends import model_profile

    model_profile.clear_cache()
    yield
    model_profile.clear_cache()
