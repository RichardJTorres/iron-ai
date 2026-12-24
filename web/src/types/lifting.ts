export interface WorkoutSet {
  idx: number;
  set_type: string;
  weight_kg: number | null;
  reps: number | null;
  distance_m: number | null;
  duration_s: number | null;
  rpe: number | null;
  e1rm_kg: number | null;
}

export interface WorkoutExercise {
  idx: number;
  exercise_template_id: string | null;
  title: string;
  notes: string | null;
  superset_id: number | null;
  primary_muscle_group: string | null;
  secondary_muscle_groups: string[];
  equipment: string | null;
  sets: WorkoutSet[];
}

export interface Workout {
  id: string;
  title: string;
  description: string | null;
  start_time_utc: string | null;
  end_time_utc: string | null;
  local_date: string;
  duration_s: number | null;
  total_volume_kg: number;
  total_working_sets: number;
  avg_rpe: number | null;
  perceived_exertion: number | null;
  user_notes: string | null;
  deep_dive_report: string | null;
  deep_dive_completed_at: string | null;
  deep_dive_model?: string | null;
  has_deep_dive?: boolean;
  is_pr_session?: boolean;
  summary?: string;
  primary_muscles: string[];
  exercises: WorkoutExercise[];
}

export interface RoutineSet {
  idx?: number;
  set_type: string;
  weight_kg: number | null;
  reps: number | null;
  rep_range_start: number | null;
  rep_range_end: number | null;
  duration_s?: number | null;
  distance_m?: number | null;
  target_rpe?: number | null;
}

export interface RoutineExercise {
  idx?: number;
  exercise_template_id: string;
  title: string;
  notes: string | null;
  rest_seconds: number | null;
  superset_id: number | null;
  primary_muscle_group?: string | null;
  secondary_muscle_groups?: string[];
  sets: RoutineSet[];
}

export interface Routine {
  id: string;
  folder_id: string | null;
  folder_title: string | null;
  title: string;
  notes: string | null;
  hevy_updated_at: string | null;
  exercises: RoutineExercise[];
}

export interface RoutineFolder {
  id: string;
  title: string;
  folder_index: number;
}

export interface ExerciseTemplate {
  id: string;
  title: string;
  exercise_type: string | null;
  equipment: string | null;
  primary_muscle_group: string | null;
  secondary_muscle_groups: string[];
  is_custom: boolean;
}

export interface RoutineProposal {
  action: "create" | "update";
  routine_id: string | null;
  title: string;
  folder_id: string | null;
  notes: string;
  rationale: string;
  exercises: RoutineExercise[];
  diff: {
    added_exercises: string[];
    removed_exercises: string[];
    modified_exercises: string[];
    working_sets_before: number;
    working_sets_after: number;
    exercise_count_before: number;
    exercise_count_after: number;
  };
}

export interface PersonalRecord {
  id: string;
  label: string;
  value: number;
  formatted: string;
  date: string;
  workout_id: string;
  is_new: boolean;
  previous: { value: number; formatted: string; date: string } | null;
}

export interface TrainedExercise {
  key: string;
  title: string;
  primary_muscle_group: string | null;
  sessions: number;
  working_sets: number;
  last_date: string;
}

export interface StrengthState {
  as_of: string;
  recent_4w: {
    sessions_per_wk: number;
    sets_per_wk: number;
    volume_kg_per_wk: number;
    avg_rpe: number | null;
  };
  prior_8w: {
    sessions_per_wk: number;
    sets_per_wk: number;
    volume_kg_per_wk: number;
    avg_rpe: number | null;
  };
  muscle_sets_4w_avg: Record<string, number>;
  balance: {
    push_sets_per_wk: number;
    pull_sets_per_wk: number;
    push_pull_ratio: number | null;
    quad_sets_per_wk: number;
    posterior_sets_per_wk: number;
    quad_posterior_ratio: number | null;
  };
  tracked_lifts: {
    title: string;
    primary_muscle_group: string | null;
    sessions: number;
    best_30d_e1rm_kg: number | null;
    best_all_time_e1rm_kg: number | null;
    delta_vs_prior_60d_pct: number | null;
    last_date: string;
  }[];
  flags: { kind: string; severity: "warning" | "info"; text: string }[];
}

export interface AnalyticsPayload {
  unit_system: string;
  workout_count: number;
  weekly_volume: { week: string; value: number; rolling_avg: number; is_current: boolean }[];
  weekly_sessions: {
    week: string;
    value: number;
    working_sets: number;
    rolling_avg: number;
    is_current: boolean;
  }[];
  muscle_group_sets: {
    weeks: Record<string, number | string>[];
    categories: string[];
    labels: Record<string, string>;
  };
  rpe_trend: { date: string; workout_id: string; rpe: number; rolling_avg: number }[];
  exercises: TrainedExercise[];
  records: PersonalRecord[];
  state: StrengthState;
}

export interface InsightsReport {
  status: "building" | "maintaining" | "peaking" | "overreaching" | "recovering" | "detraining" | "not_enough_data";
  headline: string;
  findings: { text: string; metric_ids: string[] }[];
  recommendations: { action: string; metric_ids: string[] }[];
}

export interface InsightsPayload {
  report: InsightsReport | null;
  generated_at: string | null;
  stale: boolean;
  workout_count?: number;
}
