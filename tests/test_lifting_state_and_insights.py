"""Tests for StrengthTrainingState, advisory flags, and AI insights helpers."""

from datetime import date, timedelta

from iron_ai.lifting.insights import (
    build_lifting_digest,
    digest_fingerprint,
    parse_insights_response,
)
from iron_ai.lifting.state import build_strength_state, render_for_prompt
from iron_ai.units import UnitSystem


def _push_heavy_workout(wid: str, day: date, sets: int = 8, rpe: float = 9.0) -> dict:
    return {
        "id": wid,
        "title": "Push Day",
        "local_date": day.isoformat(),
        "duration_s": 3600,
        "total_volume_kg": sets * 100.0 * 5,
        "total_working_sets": sets,
        "avg_rpe": rpe,
        "perceived_exertion": rpe,
        "primary_muscles": ["chest"],
        "exercises": [
            {
                "exercise_template_id": "tpl-bench",
                "title": "Bench Press (Barbell)",
                "primary_muscle_group": "chest",
                "secondary_muscle_groups": ["triceps"],
                "sets": [
                    {
                        "set_type": "normal",
                        "weight_kg": 100.0,
                        "reps": 5,
                        "rpe": rpe,
                        "e1rm_kg": 116.7,
                    }
                    for _ in range(sets)
                ],
            }
        ],
    }


def test_strength_state_flags_high_rpe_imbalance_and_readiness():
    today = date(2026, 4, 15)  # Wednesday; Monday is 2026-04-13
    # 4 consecutive completed weeks of push-only, high-RPE sessions
    workouts = [
        _push_heavy_workout(
            f"w{k}", date(2026, 4, 13) - timedelta(weeks=k) + timedelta(days=2), sets=10, rpe=9.2
        )
        for k in range(1, 5)
    ]
    readiness = [
        {
            "date": today.isoformat(),
            "sleep_quality": 2,
            "soreness": 4,
            "illness": True,
            "niggle": False,
        }
    ]

    state = build_strength_state(workouts, today, readiness=readiness)
    flag_kinds = {f["kind"] for f in state.flags}
    assert "high_rpe_streak" in flag_kinds
    assert "readiness_illness" in flag_kinds
    assert state.recent_4w["sets_per_wk"] == 10.0

    prompt_block = render_for_prompt(state, UnitSystem.IMPERIAL)
    assert "## Strength Training State" in prompt_block
    assert "Bench Press (Barbell)" in prompt_block
    assert "lb" in prompt_block


def test_insights_digest_fingerprint_and_parser():
    today = date(2026, 4, 15)
    workouts = [_push_heavy_workout(f"w{i}", today - timedelta(days=i * 4)) for i in range(1, 6)]

    digest = build_lifting_digest(workouts, UnitSystem.METRIC, today)
    assert digest["workout_count"] == 5
    fp1 = digest_fingerprint(workouts, UnitSystem.METRIC, today)
    fp2 = digest_fingerprint(workouts, UnitSystem.IMPERIAL, today)
    assert fp1 != fp2

    raw = """```json
    {
      "status": "overreaching",
      "headline": "High push RPE across 3 weeks suggests a deload.",
      "findings": [{"text": "Average RPE 9.2 across 3+ weeks.", "metric_ids": ["rpe_4w"]}],
      "recommendations": [{"action": "Cut working sets by 40% next week", "metric_ids": ["sets_4w"]}]
    }
    ```"""
    parsed = parse_insights_response(raw, digest)
    assert parsed["status"] == "overreaching"
    assert len(parsed["findings"]) == 1
    assert len(parsed["recommendations"]) == 1
