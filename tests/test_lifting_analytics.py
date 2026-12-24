"""Tests for pure strength analytics (volume, muscle sets, progression, PRs)."""

from datetime import date, timedelta

from iron_ai.lifting.analytics import (
    compute_exercise_progression,
    compute_muscle_group_sets,
    compute_personal_records,
    compute_rpe_trend,
    compute_weekly_sessions,
    compute_weekly_volume,
    list_trained_exercises,
)
from iron_ai.units import UnitSystem


def _make_workout(
    wid: str,
    day: date,
    bench_weight: float,
    bench_reps: int = 5,
    rpe: float = 8.0,
) -> dict:
    e1rm = bench_weight if bench_reps == 1 else round(bench_weight * (1 + bench_reps / 30), 1)
    return {
        "id": wid,
        "title": "Upper",
        "local_date": day.isoformat(),
        "duration_s": 3600,
        "total_volume_kg": bench_weight * bench_reps * 3 + 80.0 * 8 * 2,
        "total_working_sets": 5,
        "avg_rpe": rpe,
        "perceived_exertion": rpe,
        "primary_muscles": ["chest", "upper_back"],
        "exercises": [
            {
                "exercise_template_id": "tpl-bench",
                "title": "Bench Press (Barbell)",
                "primary_muscle_group": "chest",
                "secondary_muscle_groups": ["triceps", "shoulders"],
                "sets": [
                    {
                        "set_type": "warmup",
                        "weight_kg": 60.0,
                        "reps": 8,
                        "rpe": None,
                        "e1rm_kg": None,
                    },
                    {
                        "set_type": "normal",
                        "weight_kg": bench_weight,
                        "reps": bench_reps,
                        "rpe": rpe,
                        "e1rm_kg": e1rm,
                    },
                    {
                        "set_type": "normal",
                        "weight_kg": bench_weight,
                        "reps": bench_reps,
                        "rpe": rpe,
                        "e1rm_kg": e1rm,
                    },
                    {
                        "set_type": "normal",
                        "weight_kg": bench_weight,
                        "reps": bench_reps,
                        "rpe": rpe,
                        "e1rm_kg": e1rm,
                    },
                ],
            },
            {
                "exercise_template_id": "tpl-row",
                "title": "Bent Over Row (Barbell)",
                "primary_muscle_group": "upper_back",
                "secondary_muscle_groups": ["lats", "biceps"],
                "sets": [
                    {
                        "set_type": "normal",
                        "weight_kg": 80.0,
                        "reps": 8,
                        "rpe": 8.0,
                        "e1rm_kg": 101.3,
                    },
                    {
                        "set_type": "normal",
                        "weight_kg": 80.0,
                        "reps": 8,
                        "rpe": 8.0,
                        "e1rm_kg": 101.3,
                    },
                ],
            },
        ],
    }


def test_weekly_volume_sessions_and_muscle_sets():
    today = date(2026, 4, 15)
    workouts = [
        _make_workout("w1", today - timedelta(days=21), 90.0),
        _make_workout("w2", today - timedelta(days=14), 95.0),
        _make_workout("w3", today - timedelta(days=7), 100.0),
        _make_workout("w4", today - timedelta(days=1), 105.0),
    ]

    vol = compute_weekly_volume(workouts, today)
    assert len(vol) == 4
    assert vol[-1]["is_current"] is True

    sess = compute_weekly_sessions(workouts, today)
    assert sum(s["value"] for s in sess) == 4
    assert sess[-1]["working_sets"] == 5

    # Primary + 0.5x secondary credit
    mg_with_sec = compute_muscle_group_sets(workouts, today, include_secondary=True)
    latest_wk = mg_with_sec["weeks"][-1]
    assert latest_wk["chest"] == 3.0  # warmup excluded!
    assert latest_wk["triceps"] == 1.5  # 3 * 0.5

    mg_primary_only = compute_muscle_group_sets(workouts, today, include_secondary=False)
    assert "triceps" not in mg_primary_only["categories"]
    assert mg_primary_only["weeks"][-1]["chest"] == 3.0


def test_progression_rpe_and_personal_records():
    today = date(2026, 4, 15)
    workouts = [
        _make_workout("w1", today - timedelta(days=28), 90.0, rpe=7.5),
        _make_workout("w2", today - timedelta(days=21), 95.0, rpe=8.0),
        _make_workout("w3", today - timedelta(days=14), 100.0, rpe=8.5),
        _make_workout("w4", today - timedelta(days=2), 107.5, rpe=9.0),
    ]

    listed = list_trained_exercises(workouts)
    assert listed[0]["key"] == "tpl-bench"
    assert listed[0]["sessions"] == 4

    prog = compute_exercise_progression(workouts, "tpl-bench")
    assert len(prog["points"]) == 4
    assert prog["points"][-1]["top_weight_kg"] == 107.5

    rpe = compute_rpe_trend(workouts, today)
    assert len(rpe) == 4
    assert rpe[-1]["rpe"] == 9.0

    prs = compute_personal_records(workouts, today, UnitSystem.METRIC)
    bench_pr = next(r for r in prs if r["id"] == "e1rm:Bench Press (Barbell)")
    assert bench_pr["is_new"] is True
    assert bench_pr["workout_id"] == "w4"
    assert bench_pr["previous"] is not None
