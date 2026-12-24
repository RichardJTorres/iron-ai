"""Tests for coach routine proposals and BaseBackend proposal queueing."""

import pytest

from iron_ai import db
from iron_ai.backends.base import BaseBackend
from iron_ai.budget import Limits, TurnBudget
from iron_ai.hevy_sync import transform_routine
from iron_ai.routine_proposals import build_routine_proposal
from iron_ai.units import UnitSystem


class _DummyBackend(BaseBackend):
    def __init__(self):
        self._history = []
        self._budget = TurnBudget(Limits())
        self.turn_id = None

    @property
    def label(self) -> str:
        return "dummy"

    @property
    def supports_attachments(self) -> bool:
        return False

    def stream_turn(self, system, user_input, on_token, attachments=None):
        return "", [], []

    def _stateless_turn(self, system, user_input, on_token):
        return "", None


def test_build_routine_proposal_create_update_and_validation(
    tmp_db, sample_templates, sample_hevy_routine
):
    for t in sample_templates:
        db.upsert_exercise_template(t)
    tmap = db.get_exercise_template_map()
    r_row, r_ex = transform_routine(sample_hevy_routine)
    db.upsert_routine(r_row, r_ex)
    existing = db.get_routine("rt-uuid-001")

    # Update converts lbs -> kg and computes diff
    proposal = build_routine_proposal(
        {
            "action": "update",
            "routine_id": "rt-uuid-001",
            "title": "Upper Body A",
            "rationale": "Add RDL and progress bench to 225 lbs",
            "weight_unit": "lbs",
            "exercises": [
                {
                    "exercise_template_id": "tpl-bench",
                    "rest_seconds": 180,
                    "sets": [
                        {"set_type": "normal", "weight": 225, "reps": 5},
                        {"set_type": "normal", "weight": 225, "reps": 5},
                        {"set_type": "normal", "weight": 225, "reps": 5},
                    ],
                },
                {
                    "exercise_template_id": "tpl-rdl",
                    "rest_seconds": 120,
                    "sets": [
                        {
                            "set_type": "normal",
                            "weight": 185,
                            "rep_range_start": 8,
                            "rep_range_end": 10,
                        }
                    ],
                },
            ],
        },
        existing,
        tmap,
        UnitSystem.IMPERIAL,
    )
    assert proposal["action"] == "update"
    assert abs(proposal["exercises"][0]["sets"][0]["weight_kg"] - 102.06) < 0.2
    assert any("Romanian Deadlift" in line for line in proposal["diff"]["added_exercises"])
    assert any("Bent Over Row" in line for line in proposal["diff"]["removed_exercises"])
    assert proposal["diff"]["working_sets_before"] == 4
    assert proposal["diff"]["working_sets_after"] == 4

    # Unknown template id rejected
    with pytest.raises(ValueError, match="unknown exercise_template_id"):
        build_routine_proposal(
            {
                "action": "create",
                "title": "Bad",
                "exercises": [{"exercise_template_id": "fake-id", "sets": [{"reps": 5}]}],
            },
            None,
            tmap,
        )

    # Invalid set_type rejected and empty folder_id normalized to None
    with pytest.raises(ValueError, match="invalid set type"):
        build_routine_proposal(
            {
                "action": "create",
                "title": "Bad Set",
                "exercises": [
                    {
                        "exercise_template_id": "tpl-bench",
                        "sets": [{"set_type": "working", "reps": 5}],
                    }
                ],
            },
            None,
            tmap,
        )

    clean = build_routine_proposal(
        {
            "action": "create",
            "title": "Unfiled Split",
            "folder_id": "  ",
            "exercises": [{"exercise_template_id": "tpl-bench", "sets": [{"reps": 5}]}],
        },
        None,
        tmap,
    )
    assert clean["folder_id"] is None


def test_backend_propose_routine_change_queues_pending_without_pushing(tmp_db, sample_templates):
    for t in sample_templates:
        db.upsert_exercise_template(t)

    backend = _DummyBackend()
    memories, proposals = [], []
    result = backend._run_tool(
        "propose_routine_change",
        {
            "action": "create",
            "title": "Leg Day A",
            "weight_unit": "kg",
            "exercises": [
                {
                    "exercise_template_id": "tpl-squat",
                    "rest_seconds": 180,
                    "sets": [{"set_type": "normal", "weight": 120, "reps": 5}],
                }
            ],
        },
        memories,
        proposals,
    )
    assert "Not pushed to HEVY yet" in result
    assert len(proposals) == 1
    assert len(backend.take_routine_proposals()) == 1
    assert db.get_routine_count() == 0  # never auto-saved/pushed
