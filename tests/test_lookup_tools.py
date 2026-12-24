"""Tests for all 7 strength read-only lookup tools."""

from datetime import date

from iron_ai import db
from iron_ai.hevy_sync import transform_routine, transform_workout
from iron_ai.lookup_tools import READ_TOOL_NAMES, run_read_tool
from iron_ai.units import UnitSystem


def _seed(sample_templates, sample_hevy_workout, sample_hevy_routine):
    for t in sample_templates:
        db.upsert_exercise_template(t)
    row, exercises = transform_workout(sample_hevy_workout, tz_name="UTC")
    db.upsert_workout(row, exercises)
    db.upsert_routine_folder({"id": 42, "title": "Upper/Lower", "index": 0})
    r_row, r_ex = transform_routine(sample_hevy_routine)
    db.upsert_routine(r_row, r_ex)


def test_all_seven_read_tools(tmp_db, sample_templates, sample_hevy_workout, sample_hevy_routine):
    _seed(sample_templates, sample_hevy_workout, sample_hevy_routine)
    assert len(READ_TOOL_NAMES) == 7

    kwargs = dict(
        load_workouts=db.get_all_workouts,
        load_routines=db.get_all_routines,
        load_templates=db.get_exercise_template_map,
        units=UnitSystem.METRIC,
        today=date(2026, 4, 15),
    )

    res_search = run_read_tool("search_workouts", {"muscle_group": "chest"}, **kwargs)
    assert "Upper Body A" in res_search
    assert "wk-uuid-001" in res_search

    res_detail = run_read_tool(
        "get_workout_detail", {"workout_id_or_date": "wk-uuid-001"}, **kwargs
    )
    assert "110.0 kg × 1" in res_detail
    assert "Paused reps" in res_detail

    res_hist = run_read_tool("get_exercise_history", {"exercise_name": "Bench Press"}, **kwargs)
    assert "Bench Press (Barbell)" in res_hist

    res_vol = run_read_tool("get_muscle_volume", {"weeks": 4}, **kwargs)
    assert "Chest" in res_vol

    res_rt = run_read_tool("get_routines", {"folder": "Upper"}, **kwargs)
    assert "rt-uuid-001" in res_rt
    assert "tpl-bench" in res_rt

    res_tpl = run_read_tool("search_exercise_templates", {"query": "Squat"}, **kwargs)
    assert "tpl-squat" in res_tpl
    assert "quadriceps" in res_tpl

    res_prs = run_read_tool("get_prs", {}, **kwargs)
    assert "No personal records" in res_prs  # only 1 session seeded

    # Bad argument returns Error string, never raises
    res_err = run_read_tool("search_workouts", {"date_from": "not-a-date"}, **kwargs)
    assert res_err.startswith("Error:")
