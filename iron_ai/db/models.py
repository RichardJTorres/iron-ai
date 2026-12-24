"""SQLModel table definitions for Iron AI (normalized strength & HEVY schema)."""

from typing import Any, ClassVar, Optional

import sqlalchemy as sa
from sqlmodel import Column, Field, SQLModel

from ..units import Measurement, Quantity, UnitSystem, measure

MeasurementSpec = dict[str, tuple[Quantity, float]]


class MeasuredModel:
    """Mixin for models that store SI measurements."""

    __measurements__: ClassVar[MeasurementSpec] = {}

    @classmethod
    def measure_field(
        cls, row: dict[str, Any], field: str, system: UnitSystem
    ) -> Measurement | None:
        qty, scale = cls.__measurements__[field]
        return measure(row.get(field), qty, system, scale=scale)

    @classmethod
    def measure_row(cls, row: dict[str, Any], system: UnitSystem) -> dict[str, Measurement]:
        return {
            f: m
            for f in cls.__measurements__
            if (m := cls.measure_field(row, f, system)) is not None
        }

    def measurement(self, field: str, system: UnitSystem) -> Measurement | None:
        return self.measure_field({field: getattr(self, field)}, field, system)

    def measurements(self, system: UnitSystem) -> dict[str, Measurement]:
        return self.measure_row({f: getattr(self, f) for f in self.__measurements__}, system)


# ── Strength & HEVY domain tables ─────────────────────────────────────────────


class ExerciseTemplate(SQLModel, table=True):
    """HEVY exercise template metadata (built-in and custom)."""

    __tablename__ = "exercise_templates"

    id: str = Field(primary_key=True)
    title: str = Field(default="")
    type: Optional[str] = None  # weight_reps, bodyweight_reps, assisted_bodyweight, duration, etc.
    primary_muscle_group: Optional[str] = None
    secondary_muscle_groups_json: Optional[str] = Field(
        default=None, sa_column=Column(sa.Text, nullable=True)
    )
    equipment: Optional[str] = None
    is_custom: bool = Field(
        default=False, sa_column=Column(sa.Boolean, nullable=False, server_default=sa.text("0"))
    )
    updated_at: Optional[str] = Field(
        default=None, sa_column=Column(sa.Text, server_default=sa.text("datetime('now')"))
    )


class Workout(MeasuredModel, SQLModel, table=True):
    """One completed lifting session synced from HEVY (native UUID primary key)."""

    __tablename__ = "workouts"
    __table_args__ = (sa.Index("ix_workouts_local_date", "local_date"),)
    __measurements__: ClassVar[MeasurementSpec] = {
        "total_volume_kg": (Quantity.MASS, 1.0),
    }

    id: str = Field(primary_key=True)  # HEVY workout UUID
    title: str = Field(default="Workout")
    description: Optional[str] = Field(default=None, sa_column=Column(sa.Text, nullable=True))
    start_time_utc: Optional[str] = None
    end_time_utc: Optional[str] = None
    local_date: str = Field(default="")  # YYYY-MM-DD in athlete's local timezone
    duration_s: Optional[int] = None
    total_volume_kg: float = Field(default=0.0)
    total_working_sets: int = Field(default=0)
    avg_rpe: Optional[float] = None
    perceived_exertion: Optional[float] = None  # Athlete session RPE (1-10)
    user_notes: Optional[str] = Field(default=None, sa_column=Column(sa.Text, nullable=True))
    deep_dive_report: Optional[str] = Field(default=None, sa_column=Column(sa.Text, nullable=True))
    deep_dive_completed_at: Optional[str] = None
    deep_dive_model: Optional[str] = None
    raw_json: Optional[str] = Field(default=None, sa_column=Column(sa.Text, nullable=True))
    updated_at: Optional[str] = Field(
        default=None, sa_column=Column(sa.Text, server_default=sa.text("datetime('now')"))
    )


class WorkoutExercise(SQLModel, table=True):
    """One exercise performed inside a workout, preserving order, notes, and superset grouping."""

    __tablename__ = "workout_exercises"
    __table_args__ = (
        sa.Index("ix_workout_exercises_workout_idx", "workout_id", "idx"),
        sa.Index("ix_workout_exercises_template", "exercise_template_id"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    workout_id: str = Field(
        sa_column=Column(sa.Text, sa.ForeignKey("workouts.id", ondelete="CASCADE"), nullable=False)
    )
    idx: int = Field(default=0)
    exercise_template_id: Optional[str] = None
    title: str = Field(default="Exercise")
    notes: Optional[str] = Field(default=None, sa_column=Column(sa.Text, nullable=True))
    superset_id: Optional[int] = None


class WorkoutSet(MeasuredModel, SQLModel, table=True):
    """One set inside a WorkoutExercise."""

    __tablename__ = "workout_sets"
    __table_args__ = (sa.Index("ix_workout_sets_exercise_idx", "workout_exercise_id", "idx"),)
    __measurements__: ClassVar[MeasurementSpec] = {
        "weight_kg": (Quantity.MASS, 1.0),
        "e1rm_kg": (Quantity.MASS, 1.0),
    }

    id: Optional[int] = Field(default=None, primary_key=True)
    workout_exercise_id: int = Field(
        sa_column=Column(
            sa.Integer, sa.ForeignKey("workout_exercises.id", ondelete="CASCADE"), nullable=False
        )
    )
    idx: int = Field(default=0)
    set_type: str = Field(default="normal")  # normal | warmup | dropset | failure
    weight_kg: Optional[float] = None
    reps: Optional[int] = None
    distance_m: Optional[float] = None
    duration_s: Optional[int] = None
    rpe: Optional[float] = None
    e1rm_kg: Optional[float] = None  # Exact weight for 1RM; Epley for 2..12 reps


class RoutineFolder(SQLModel, table=True):
    """HEVY routine folder (e.g. 'PPL Block', 'Upper / Lower')."""

    __tablename__ = "routine_folders"

    id: str = Field(primary_key=True)
    title: str = Field(default="Folder")
    idx: int = Field(default=0)
    updated_at: Optional[str] = Field(
        default=None, sa_column=Column(sa.Text, server_default=sa.text("datetime('now')"))
    )


class Routine(SQLModel, table=True):
    """One HEVY routine template synced bidirectionally with /v1/routines."""

    __tablename__ = "routines"

    id: str = Field(primary_key=True)  # HEVY routine UUID
    folder_id: Optional[str] = None
    title: str = Field(default="Routine")
    notes: Optional[str] = Field(default=None, sa_column=Column(sa.Text, nullable=True))
    hevy_updated_at: Optional[str] = None
    raw_json: Optional[str] = Field(default=None, sa_column=Column(sa.Text, nullable=True))
    updated_at: Optional[str] = Field(
        default=None, sa_column=Column(sa.Text, server_default=sa.text("datetime('now')"))
    )


class RoutineExercise(SQLModel, table=True):
    """One planned exercise inside a Routine."""

    __tablename__ = "routine_exercises"
    __table_args__ = (sa.Index("ix_routine_exercises_routine_idx", "routine_id", "idx"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    routine_id: str = Field(
        sa_column=Column(sa.Text, sa.ForeignKey("routines.id", ondelete="CASCADE"), nullable=False)
    )
    idx: int = Field(default=0)
    exercise_template_id: str
    title: str = Field(default="Exercise")
    notes: Optional[str] = Field(default=None, sa_column=Column(sa.Text, nullable=True))
    rest_seconds: Optional[int] = None
    superset_id: Optional[int] = None


class RoutineSet(SQLModel, table=True):
    """One planned set inside a RoutineExercise."""

    __tablename__ = "routine_sets"
    __table_args__ = (sa.Index("ix_routine_sets_exercise_idx", "routine_exercise_id", "idx"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    routine_exercise_id: int = Field(
        sa_column=Column(
            sa.Integer, sa.ForeignKey("routine_exercises.id", ondelete="CASCADE"), nullable=False
        )
    )
    idx: int = Field(default=0)
    set_type: str = Field(default="normal")
    weight_kg: Optional[float] = None
    reps: Optional[int] = None
    rep_range_start: Optional[int] = None
    rep_range_end: Optional[int] = None
    duration_s: Optional[int] = None
    distance_m: Optional[float] = None
    target_rpe: Optional[float] = None


# ── Shared platform tables (compatible with strides-ai) ───────────────────────


class Conversation(SQLModel, table=True):
    __tablename__ = "conversations"

    id: Optional[int] = Field(default=None, primary_key=True)
    role: str
    content: str
    mode: str = Field(default="lifting")
    model: Optional[str] = None
    notice: Optional[str] = Field(default=None, sa_column=Column(sa.Text, nullable=True))
    receipt_json: Optional[str] = Field(default=None, sa_column=Column(sa.Text, nullable=True))
    created_at: Optional[str] = Field(
        default=None, sa_column=Column(sa.Text, server_default=sa.text("datetime('now')"))
    )


class ChatTurnMutation(SQLModel, table=True):
    __tablename__ = "chat_turn_mutations"

    id: Optional[int] = Field(default=None, primary_key=True)
    turn_id: int = Field(index=True)
    kind: str  # memory | profile_proposal | routine_proposal
    state: str = "committed"  # committed | pending
    payload_json: str = Field(sa_column=Column(sa.Text, nullable=False))
    created_at: Optional[str] = Field(
        default=None, sa_column=Column(sa.Text, server_default=sa.text("datetime('now')"))
    )


class ChatTurn(SQLModel, table=True):
    __tablename__ = "chat_turns"

    id: Optional[int] = Field(default=None, primary_key=True)
    mode: str = Field(default="lifting")
    status: str = "running"  # running | done | failed | cancelled | interrupted
    user_message_id: Optional[int] = None
    assistant_message_id: Optional[int] = None
    partial_text: str = Field(
        default="", sa_column=Column(sa.Text, nullable=False, server_default="")
    )
    events_json: str = Field(
        default="{}", sa_column=Column(sa.Text, nullable=False, server_default="{}")
    )
    delivered: bool = Field(default=False)
    budget_json: Optional[str] = Field(default=None, sa_column=Column(sa.Text, nullable=True))
    started_at: Optional[str] = Field(
        default=None, sa_column=Column(sa.Text, server_default=sa.text("datetime('now')"))
    )
    updated_at: Optional[str] = Field(
        default=None, sa_column=Column(sa.Text, server_default=sa.text("datetime('now')"))
    )


class LlmUsage(SQLModel, table=True):
    __tablename__ = "llm_usage"

    id: Optional[int] = Field(default=None, primary_key=True)
    ts: Optional[str] = Field(
        default=None, sa_column=Column(sa.Text, server_default=sa.text("datetime('now')"))
    )
    source: str  # chat | deep_dive | insights | memory_review
    provider: str
    model: str
    mode: Optional[str] = None
    turn_id: Optional[int] = None
    input_total: Optional[int] = None
    cache_read: Optional[int] = None
    cache_write: Optional[int] = None
    output_total: Optional[int] = None
    reasoning: Optional[int] = None


class Memory(SQLModel, table=True):
    __tablename__ = "memories"

    id: Optional[int] = Field(default=None, primary_key=True)
    category: str
    content: str = Field(sa_column=Column(sa.Text, unique=True, nullable=False))
    status: str = "current"
    topic: Optional[str] = None
    effective_from: Optional[str] = None
    effective_until: Optional[str] = None
    created_at: Optional[str] = Field(
        default=None, sa_column=Column(sa.Text, server_default=sa.text("datetime('now')"))
    )


class Setting(SQLModel, table=True):
    __tablename__ = "settings"

    key: str = Field(primary_key=True)
    value: str


class Profile(SQLModel, table=True):
    __tablename__ = "profiles"

    mode: str = Field(primary_key=True)
    fields_json: str
    updated_at: Optional[str] = Field(
        default=None, sa_column=Column(sa.Text, server_default=sa.text("datetime('now')"))
    )


class DailyReadiness(SQLModel, table=True):
    """One subjective readiness check-in per local calendar day (YYYY-MM-DD)."""

    __tablename__ = "daily_readiness"

    date: str = Field(primary_key=True)
    sleep_quality: Optional[int] = None  # 1 (Poor) .. 5 (Great)
    soreness: Optional[int] = None  # 1 (Fresh) .. 5 (Very sore)
    resting_hr: Optional[int] = None  # bpm
    hrv_ms: Optional[float] = None  # ms (rMSSD)
    niggle: bool = Field(
        default=False, sa_column=Column(sa.Boolean, nullable=False, server_default=sa.text("0"))
    )
    illness: bool = Field(
        default=False, sa_column=Column(sa.Boolean, nullable=False, server_default=sa.text("0"))
    )
    notes: Optional[str] = Field(default=None, sa_column=Column(sa.Text, nullable=True))
    updated_at: Optional[str] = Field(
        default=None, sa_column=Column(sa.Text, server_default=sa.text("datetime('now')"))
    )
