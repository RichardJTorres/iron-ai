"""Tests for coach system prompt, workout attachment card, and FastAPI endpoints."""

from fastapi.testclient import TestClient

from iron_ai import db
from iron_ai.activity_context import build_workout_card
from iron_ai.api.app import app
from iron_ai.coach import build_system
from iron_ai.hevy_sync import transform_routine, transform_workout
from iron_ai.units import UnitSystem


def test_coach_prompt_and_workout_card(
    tmp_db, sample_templates, sample_hevy_workout, sample_hevy_routine
):
    for t in sample_templates:
        db.upsert_exercise_template(t)
    w_row, w_ex = transform_workout(sample_hevy_workout, tz_name="UTC")
    db.upsert_workout(w_row, w_ex)
    r_row, r_ex = transform_routine(sample_hevy_routine)
    db.upsert_routine(r_row, r_ex)

    workouts = db.get_all_workouts()
    routines = db.get_all_routines()

    prompt = str(
        build_system(
            profile="## Athlete Profile\nGoal: 140 kg bench",
            memories=[],
            mode="lifting",
            workouts=workouts,
            routines=routines,
            units=UnitSystem.METRIC,
        )
    )
    assert "Strength Training State" in prompt
    assert "Strength Coaching Principles" in prompt
    assert "Active HEVY Routines" in prompt
    assert "Upper Body A" in prompt
    assert "propose_routine_change" in prompt

    card = build_workout_card(workouts[0], UnitSystem.METRIC)
    assert "Attached Workout: Upper Body A" in card
    assert "Bench Press (Barbell)" in card
    assert "110.0 kg × 1" in card
    assert "Paused reps" in card


def test_api_routes_work_without_strava_config(
    tmp_db, sample_templates, sample_hevy_workout, sample_hevy_routine, monkeypatch
):
    monkeypatch.setenv("APP_PASSWORD", "")
    monkeypatch.setenv("HEVY_API_KEY", "")
    from iron_ai.config import get_settings

    get_settings.cache_clear()

    for t in sample_templates:
        db.upsert_exercise_template(t)
    w_row, w_ex = transform_workout(sample_hevy_workout, tz_name="UTC")
    db.upsert_workout(w_row, w_ex)
    r_row, r_ex = transform_routine(sample_hevy_routine)
    db.upsert_routine(r_row, r_ex)

    with TestClient(app) as client:
        assert client.get("/api/health").json() == {"status": "ok"}

        st = client.get("/api/hevy/status").json()
        assert st["configured"] is False
        assert st["workout_count"] == 1
        assert st["routine_count"] == 1
        assert st["template_count"] == 4

        w_list = client.get("/api/workouts").json()
        assert len(w_list["workouts"]) == 1
        assert w_list["workouts"][0]["id"] == "wk-uuid-001"

        patched = client.patch(
            "/api/workouts/wk-uuid-001/notes",
            json={"user_notes": "Solid top set", "perceived_exertion": 8.5},
        )
        assert patched.status_code == 200
        assert patched.json()["user_notes"] == "Solid top set"

        rt = client.get("/api/routines").json()
        assert len(rt["routines"]) == 1

        tpls = client.get("/api/exercise-templates?q=Squat").json()
        assert len(tpls["templates"]) == 1
        assert tpls["templates"][0]["id"] == "tpl-squat"

        an = client.get("/api/analytics").json()
        assert an["workout_count"] == 1
        assert len(an["exercises"]) == 2

        ex_prog = client.get("/api/analytics/exercise?key=tpl-bench").json()
        assert len(ex_prog["points"]) == 1

        prof = client.get("/api/profile").json()
        assert "races" not in prof
        assert prof["mode"] == "lifting"
