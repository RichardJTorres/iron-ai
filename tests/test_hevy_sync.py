"""Tests for HEVY v1 transformation, incremental sync, and bidirectional routine push."""

from unittest.mock import MagicMock

import pytest

from iron_ai import db
from iron_ai.hevy_analysis import estimate_1rm
from iron_ai.hevy_sync import (
    EVENTS_CURSOR_KEY,
    build_hevy_routine_payload,
    push_routine_to_hevy,
    sync_routines,
    sync_workouts,
    transform_workout,
)


def test_estimate_1rm_exact_for_singles_and_epley_for_reps():
    assert estimate_1rm(140.0, 1) == 140.0  # never inflated by 1 + 1/30
    assert estimate_1rm(100.0, 5) == round(100.0 * (1 + 5 / 30), 1)
    assert estimate_1rm(100.0, 12) == 140.0
    assert estimate_1rm(100.0, 13) is None
    assert estimate_1rm(0.0, 5) is None
    assert estimate_1rm(100.0, 0) is None


def test_transform_workout_timezone_and_warmup_exclusion(sample_hevy_workout):
    # 2026-04-11T02:00:00Z is 2026-04-10 in America/Los_Angeles
    w = {
        **sample_hevy_workout,
        "start_time": "2026-04-11T02:00:00Z",
        "end_time": "2026-04-11T03:00:00Z",
    }
    row, exercises = transform_workout(w, tz_name="America/Los_Angeles")
    assert row["local_date"] == "2026-04-10"
    assert row["duration_s"] == 3600
    # Warmup (60x8=480) excluded: 100x5 + 100x5 + 110x1 + 80x8 + 80x8 = 2390
    assert row["total_working_sets"] == 5
    assert row["total_volume_kg"] == 2390.0
    assert row["avg_rpe"] == 8.4  # (8.0 + 8.5 + 9.0 + 8.0 + 8.5) / 5
    # Exact 1RM on the 110kg x 1 set
    bench_sets = exercises[0]["sets"]
    assert bench_sets[0]["e1rm_kg"] is None  # warmup
    assert bench_sets[3]["e1rm_kg"] == 110.0


def test_upsert_workout_preserves_local_notes_and_deep_dive(
    tmp_db, sample_templates, sample_hevy_workout
):
    for t in sample_templates:
        db.upsert_exercise_template(t)
    row, exercises = transform_workout(sample_hevy_workout, tz_name="UTC")
    db.upsert_workout(row, exercises)
    db.update_workout_fields(
        row["id"],
        {
            "user_notes": "Felt snappy",
            "perceived_exertion": 8.5,
            "deep_dive_report": "Great bench volume",
            "deep_dive_completed_at": "2026-04-10T20:00:00Z",
        },
    )

    # Re-sync from HEVY updates title/volume but preserves local annotations
    updated_w = {**sample_hevy_workout, "title": "Upper Body A (Edited)"}
    row2, ex2 = transform_workout(updated_w, tz_name="UTC")
    db.upsert_workout(row2, ex2)

    loaded = db.get_workout(row["id"])
    assert loaded["title"] == "Upper Body A (Edited)"
    assert loaded["user_notes"] == "Felt snappy"
    assert loaded["perceived_exertion"] == 8.5
    assert loaded["deep_dive_report"] == "Great bench volume"
    assert "chest" in loaded["primary_muscles"]
    assert loaded["exercises"][0]["secondary_muscle_groups"] == ["triceps", "shoulders"]


def test_sync_workouts_incremental_events_pagination_and_deletes(
    tmp_db, sample_templates, sample_hevy_workout
):
    for t in sample_templates:
        db.upsert_exercise_template(t)
    # Seed one existing workout and cursor
    row, exercises = transform_workout(sample_hevy_workout, tz_name="UTC")
    db.upsert_workout(row, exercises)
    db.set_setting(EVENTS_CURSOR_KEY, "2026-04-10T00:00:00Z")

    client = MagicMock()
    new_workout = {**sample_hevy_workout, "id": "wk-uuid-002", "title": "Lower Body A"}
    client.get_workout_events.side_effect = [
        {"page_count": 2, "events": [{"type": "updated", "workout": new_workout}]},
        {"page_count": 2, "events": [{"type": "deleted", "id": "wk-uuid-001"}]},
    ]

    result = sync_workouts(full=False, client=client)
    assert result["upserted"] == 1
    assert result["deleted"] == 1
    assert db.get_workout("wk-uuid-001") is None
    assert db.get_workout("wk-uuid-002") is not None

    # Full sync with null page_count prunes workouts removed in HEVY
    client.get_workouts.return_value = {
        "page_count": None,
        "workouts": [sample_hevy_workout],
    }
    full_res = sync_workouts(full=True, client=client)
    assert full_res["upserted"] == 1
    assert full_res["deleted"] == 1
    assert db.get_workout("wk-uuid-001") is not None
    assert db.get_workout("wk-uuid-002") is None


def test_bidirectional_routine_payload_and_push(tmp_db, sample_templates, sample_hevy_routine):
    for t in sample_templates:
        db.upsert_exercise_template(t)
    tmap = db.get_exercise_template_map()

    spec = {
        "title": "Upper A",
        "folder_id": "42",
        "notes": "Push hard",
        "exercises": [
            {
                "exercise_template_id": "tpl-bench",
                "rest_seconds": 180,
                "sets": [
                    {
                        "set_type": "normal",
                        "weight_kg": 100.0,
                        "rep_range_start": 5,
                        "rep_range_end": 8,
                    }
                ],
            }
        ],
    }

    create_payload = build_hevy_routine_payload(spec, tmap, include_folder=True)
    assert create_payload["folder_id"] == 42
    assert create_payload["exercises"][0]["sets"][0]["rep_range"] == {"start": 5, "end": 8}

    update_payload = build_hevy_routine_payload(spec, tmap, include_folder=False)
    assert "folder_id" not in update_payload

    # Invalid template id is rejected before hitting HEVY
    bad_spec = {
        **spec,
        "exercises": [{"exercise_template_id": "nonexistent", "sets": [{"reps": 5}]}],
    }
    with pytest.raises(ValueError, match="unknown exercise_template_id"):
        build_hevy_routine_payload(bad_spec, tmap)

    # Push create & update via mocked HEVY client
    client = MagicMock()
    client.create_routine.return_value = {"routine": [sample_hevy_routine]}
    saved = push_routine_to_hevy(spec, routine_id=None, client=client)
    assert saved["id"] == "rt-uuid-001"
    assert db.get_routine("rt-uuid-001") is not None
    client.create_routine.assert_called_once()

    client.update_routine.return_value = {"routine": {**sample_hevy_routine, "title": "Upper A v2"}}
    updated = push_routine_to_hevy(spec, routine_id="rt-uuid-001", client=client)
    assert updated["title"] == "Upper A v2"
    client.update_routine.assert_called_once()


def test_sync_routines_pulls_folders_and_prunes_stale(
    tmp_db, sample_templates, sample_hevy_routine
):
    for t in sample_templates:
        db.upsert_exercise_template(t)
    client = MagicMock()
    client.get_routine_folders.return_value = {
        "page_count": 1,
        "routine_folders": [{"id": 42, "title": "PPL Split", "index": 0}],
    }
    client.get_routines.return_value = {"page_count": 1, "routines": [sample_hevy_routine]}
    res = sync_routines(client=client)
    assert res["folders"] == 1
    assert res["routines"] == 1
    loaded = db.get_routine("rt-uuid-001")
    assert loaded["folder_title"] == "PPL Split"
