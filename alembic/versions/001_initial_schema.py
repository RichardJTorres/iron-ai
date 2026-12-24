"""Initial Iron AI schema: normalized HEVY workouts, routines, templates, and coaching platform."""

import sqlalchemy as sa
from alembic import op

revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "exercise_templates",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("title", sa.Text, nullable=False, server_default=""),
        sa.Column("type", sa.Text, nullable=True),
        sa.Column("primary_muscle_group", sa.Text, nullable=True),
        sa.Column("secondary_muscle_groups_json", sa.Text, nullable=True),
        sa.Column("equipment", sa.Text, nullable=True),
        sa.Column("is_custom", sa.Boolean, nullable=False, server_default=sa.text("0")),
        sa.Column("updated_at", sa.Text, server_default=sa.text("datetime('now')")),
    )

    op.create_table(
        "workouts",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("title", sa.Text, nullable=False, server_default="Workout"),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("start_time_utc", sa.Text, nullable=True),
        sa.Column("end_time_utc", sa.Text, nullable=True),
        sa.Column("local_date", sa.Text, nullable=False, server_default=""),
        sa.Column("duration_s", sa.Integer, nullable=True),
        sa.Column("total_volume_kg", sa.Float, nullable=False, server_default="0"),
        sa.Column("total_working_sets", sa.Integer, nullable=False, server_default="0"),
        sa.Column("avg_rpe", sa.Float, nullable=True),
        sa.Column("perceived_exertion", sa.Float, nullable=True),
        sa.Column("user_notes", sa.Text, nullable=True),
        sa.Column("deep_dive_report", sa.Text, nullable=True),
        sa.Column("deep_dive_completed_at", sa.Text, nullable=True),
        sa.Column("deep_dive_model", sa.Text, nullable=True),
        sa.Column("raw_json", sa.Text, nullable=True),
        sa.Column("updated_at", sa.Text, server_default=sa.text("datetime('now')")),
    )
    op.create_index("ix_workouts_local_date", "workouts", ["local_date"])

    op.create_table(
        "workout_exercises",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "workout_id",
            sa.Text,
            sa.ForeignKey("workouts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("idx", sa.Integer, nullable=False, server_default="0"),
        sa.Column("exercise_template_id", sa.Text, nullable=True),
        sa.Column("title", sa.Text, nullable=False, server_default="Exercise"),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("superset_id", sa.Integer, nullable=True),
    )
    op.create_index("ix_workout_exercises_workout_idx", "workout_exercises", ["workout_id", "idx"])
    op.create_index("ix_workout_exercises_template", "workout_exercises", ["exercise_template_id"])

    op.create_table(
        "workout_sets",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "workout_exercise_id",
            sa.Integer,
            sa.ForeignKey("workout_exercises.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("idx", sa.Integer, nullable=False, server_default="0"),
        sa.Column("set_type", sa.Text, nullable=False, server_default="normal"),
        sa.Column("weight_kg", sa.Float, nullable=True),
        sa.Column("reps", sa.Integer, nullable=True),
        sa.Column("distance_m", sa.Float, nullable=True),
        sa.Column("duration_s", sa.Integer, nullable=True),
        sa.Column("rpe", sa.Float, nullable=True),
        sa.Column("e1rm_kg", sa.Float, nullable=True),
    )
    op.create_index("ix_workout_sets_exercise_idx", "workout_sets", ["workout_exercise_id", "idx"])

    op.create_table(
        "routine_folders",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("title", sa.Text, nullable=False, server_default="Folder"),
        sa.Column("idx", sa.Integer, nullable=False, server_default="0"),
        sa.Column("updated_at", sa.Text, server_default=sa.text("datetime('now')")),
    )

    op.create_table(
        "routines",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("folder_id", sa.Text, nullable=True),
        sa.Column("title", sa.Text, nullable=False, server_default="Routine"),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("hevy_updated_at", sa.Text, nullable=True),
        sa.Column("raw_json", sa.Text, nullable=True),
        sa.Column("updated_at", sa.Text, server_default=sa.text("datetime('now')")),
    )

    op.create_table(
        "routine_exercises",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "routine_id",
            sa.Text,
            sa.ForeignKey("routines.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("idx", sa.Integer, nullable=False, server_default="0"),
        sa.Column("exercise_template_id", sa.Text, nullable=False),
        sa.Column("title", sa.Text, nullable=False, server_default="Exercise"),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("rest_seconds", sa.Integer, nullable=True),
        sa.Column("superset_id", sa.Integer, nullable=True),
    )
    op.create_index("ix_routine_exercises_routine_idx", "routine_exercises", ["routine_id", "idx"])

    op.create_table(
        "routine_sets",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "routine_exercise_id",
            sa.Integer,
            sa.ForeignKey("routine_exercises.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("idx", sa.Integer, nullable=False, server_default="0"),
        sa.Column("set_type", sa.Text, nullable=False, server_default="normal"),
        sa.Column("weight_kg", sa.Float, nullable=True),
        sa.Column("reps", sa.Integer, nullable=True),
        sa.Column("rep_range_start", sa.Integer, nullable=True),
        sa.Column("rep_range_end", sa.Integer, nullable=True),
        sa.Column("duration_s", sa.Integer, nullable=True),
        sa.Column("distance_m", sa.Float, nullable=True),
        sa.Column("target_rpe", sa.Float, nullable=True),
    )
    op.create_index("ix_routine_sets_exercise_idx", "routine_sets", ["routine_exercise_id", "idx"])

    op.create_table(
        "conversations",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("role", sa.Text, nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("mode", sa.Text, nullable=False, server_default="lifting"),
        sa.Column("model", sa.Text, nullable=True),
        sa.Column("notice", sa.Text, nullable=True),
        sa.Column("receipt_json", sa.Text, nullable=True),
        sa.Column("created_at", sa.Text, server_default=sa.text("datetime('now')")),
    )

    op.create_table(
        "chat_turn_mutations",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("turn_id", sa.Integer, nullable=False, index=True),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("state", sa.Text, nullable=False, server_default="committed"),
        sa.Column("payload_json", sa.Text, nullable=False),
        sa.Column("created_at", sa.Text, server_default=sa.text("datetime('now')")),
    )

    op.create_table(
        "chat_turns",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("mode", sa.Text, nullable=False, server_default="lifting"),
        sa.Column("status", sa.Text, nullable=False, server_default="running"),
        sa.Column("user_message_id", sa.Integer, nullable=True),
        sa.Column("assistant_message_id", sa.Integer, nullable=True),
        sa.Column("partial_text", sa.Text, nullable=False, server_default=""),
        sa.Column("events_json", sa.Text, nullable=False, server_default="{}"),
        sa.Column("delivered", sa.Boolean, nullable=False, server_default=sa.text("0")),
        sa.Column("budget_json", sa.Text, nullable=True),
        sa.Column("started_at", sa.Text, server_default=sa.text("datetime('now')")),
        sa.Column("updated_at", sa.Text, server_default=sa.text("datetime('now')")),
    )

    op.create_table(
        "llm_usage",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("ts", sa.Text, server_default=sa.text("datetime('now')")),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("provider", sa.Text, nullable=False),
        sa.Column("model", sa.Text, nullable=False),
        sa.Column("mode", sa.Text, nullable=True),
        sa.Column("turn_id", sa.Integer, nullable=True),
        sa.Column("input_total", sa.Integer, nullable=True),
        sa.Column("cache_read", sa.Integer, nullable=True),
        sa.Column("cache_write", sa.Integer, nullable=True),
        sa.Column("output_total", sa.Integer, nullable=True),
        sa.Column("reasoning", sa.Integer, nullable=True),
    )

    op.create_table(
        "memories",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("category", sa.Text, nullable=False),
        sa.Column("content", sa.Text, unique=True, nullable=False),
        sa.Column("status", sa.Text, nullable=False, server_default="current"),
        sa.Column("topic", sa.Text, nullable=True),
        sa.Column("effective_from", sa.Text, nullable=True),
        sa.Column("effective_until", sa.Text, nullable=True),
        sa.Column("created_at", sa.Text, server_default=sa.text("datetime('now')")),
    )

    op.create_table(
        "settings",
        sa.Column("key", sa.Text, primary_key=True),
        sa.Column("value", sa.Text, nullable=False),
    )

    op.create_table(
        "profiles",
        sa.Column("mode", sa.Text, primary_key=True),
        sa.Column("fields_json", sa.Text, nullable=False),
        sa.Column("updated_at", sa.Text, server_default=sa.text("datetime('now')")),
    )

    op.create_table(
        "daily_readiness",
        sa.Column("date", sa.Text, primary_key=True),
        sa.Column("sleep_quality", sa.Integer, nullable=True),
        sa.Column("soreness", sa.Integer, nullable=True),
        sa.Column("resting_hr", sa.Integer, nullable=True),
        sa.Column("hrv_ms", sa.Float, nullable=True),
        sa.Column("niggle", sa.Boolean, nullable=False, server_default=sa.text("0")),
        sa.Column("illness", sa.Boolean, nullable=False, server_default=sa.text("0")),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("updated_at", sa.Text, server_default=sa.text("datetime('now')")),
    )


def downgrade() -> None:
    for table in (
        "daily_readiness",
        "profiles",
        "settings",
        "memories",
        "llm_usage",
        "chat_turns",
        "chat_turn_mutations",
        "conversations",
        "routine_sets",
        "routine_exercises",
        "routines",
        "routine_folders",
        "workout_sets",
        "workout_exercises",
        "workouts",
        "exercise_templates",
    ):
        op.drop_table(table)
