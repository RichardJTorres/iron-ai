# CLAUDE.md — Iron AI Architecture

Architectural reference for AI coding agents working on **Iron AI**, a dedicated HEVY-powered weightlifting and strength coaching application.

## Core Design Principles

1. **Normalized Strength Data Model** (`iron_ai/db/models.py`, `alembic/versions/001_initial_schema.py`):
   - `exercise_templates`: HEVY template catalog (`id`, `title`, `equipment`, `primary_muscle_group`, `secondary_muscle_groups_json`, `is_custom`).
   - `workouts` → `workout_exercises` → `workout_sets` (CASCADE deletes; native HEVY UUID primary key on `workouts.id`; `local_date` computed in `TIMEZONE`; local `perceived_exertion`, `user_notes`, and `deep_dive_*` preserved on HEVY re-sync).
   - `routine_folders`, `routines` → `routine_exercises` → `routine_sets` (native HEVY UUID PK on `routines.id`).
   - Platform tables: `conversations`, `chat_turns`, `chat_turn_mutations`, `llm_usage`, `memories`, `profiles`, `daily_readiness`, `settings`.
2. **Bidirectional HEVY v1 Sync** (`iron_ai/hevy_client.py`, `iron_ai/hevy_sync.py`):
   - Incremental workout sync uses `/v1/workouts/events?since=<ISO-UTC>` with full pagination and handles both `updated` and `deleted` events.
   - Routine writes (`POST /v1/routines`, `PUT /v1/routines/{id}`) validate every `exercise_template_id` against `exercise_templates`, omit `folder_id` on `PUT`, and immediately cache the response locally.
3. **Pure Strength Intelligence Layer** (`iron_ai/lifting/`):
   - Zero DB access; all time-dependent functions take `today: date` explicitly.
   - `analytics.py`: weekly tonnage, weekly sessions/working sets, muscle-group sets (primary = 1.0, secondary = 0.5 toggleable), session RPE trend, exercise list, per-exercise progression, and personal records (exact weight for 1-rep singles; Epley `weight × (1 + reps/30)` for 2–12 reps).
   - `state.py`: `StrengthTrainingState` (4w vs. 8w baseline, muscle-group weekly averages, push/pull & quad/posterior ratios, top 6 tracked lifts, advisory flags).
   - `principles.py`: `STRENGTH_PRINCIPLES` injected into the coach system prompt.
   - `insights.py`: deterministic digest, fingerprint cache key, prompt builder, and JSON parser.
4. **Coach & Safe Routine Proposals** (`iron_ai/coach.py`, `iron_ai/lookup_tools.py`, `iron_ai/routine_proposals.py`, `iron_ai/backends/`):
   - Single mode: `lifting` (`VALID_MODES = {"lifting"}`).
   - 7 read tools: `search_workouts`, `get_workout_detail`, `get_exercise_history`, `get_muscle_volume`, `get_routines`, `get_prs`, `search_exercise_templates`.
   - Write/proposal tools: `save_memory` (commits), `update_profile` (pending proposal → `[PROFILE_PROPOSAL]`), `propose_routine_change` (pending proposal → `[ROUTINE_PROPOSAL]`, never writes to HEVY until the user clicks **Approve & Push to HEVY**).
   - SSE sentinels emitted by `iron_ai/api/conversations.py`: `[MODEL]`, `[MEMORIES]`, `[ROUTINE_PROPOSAL]`, `[PROFILE_PROPOSAL]`, `[NOTICE]`, `[DONE]`.

## API Routes (`iron_ai/api/routers/`)

- `workouts.py`: `GET /api/workouts`, `GET /api/workouts/{id}`, `PATCH /api/workouts/{id}/notes`, `POST /api/workouts/{id}/deep-dive`
- `routines.py`: `GET /api/routines`, `GET /api/routines/{id}`, `POST /api/routines`, `PUT /api/routines/{id}`, `POST /api/routines/sync`, `GET /api/exercise-templates`
- `analytics.py`: `GET /api/analytics`, `GET /api/analytics/exercise`, `GET /api/analytics/insights`, `POST /api/analytics/insights`
- `sync.py`: `GET /api/hevy/status`, `POST /api/sync`, `POST /api/hevy/sync`, `POST /api/hevy/templates/sync`, `POST /api/hevy/routines/sync`
- `chat.py`: `POST /api/chat` (`workout_ids`), `GET /api/chat/active`, `GET /api/chat/pending`, `POST /api/chat/cancel`, `GET /api/chat/turns/{turn_id}/budget`
- Platform routes: `login`, `settings`, `profile`, `memories`, `readiness`, `history`, `status`, `usage`, `GET /api/health`, `GET /api/modes`

## Frontend (`web/src/`)

- Hash routing (`web/src/nav.ts`): `today`, `chat`, `workouts`, `routines`, `analytics`, `profile`, `memories`, `settings`.
- Single warm amber/orange lifting theme (`web/src/ui/theme.tsx`).
- `Workouts.tsx`: searchable/filterable workout table + slide-out detail panel with full set-by-set breakdown, RPE/notes, and Deep Dive.
- `Routines.tsx`: folder filter, routine cards, create/edit routine modal with searchable HEVY exercise template picker pushing directly to HEVY.
- `Analytics.tsx`: Insights, Muscle Volume (stacked sets + balance ratios), Lift Progression (searchable exercise picker), Volume & Effort, Personal Records.
- `Chat.tsx` + `RoutineProposalCard.tsx`: workout picker (`workout_ids`), SSE streaming, routine diff confirmation card.

## Environment Variables (`iron_ai/config.py`)

`HEVY_API_KEY`, `TIMEZONE`, `PROVIDER`, `ANTHROPIC_API_KEY`, `CLAUDE_MODEL`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `OLLAMA_HOST`, `OLLAMA_MODEL`, `THINKING_EFFORT`, `CHAT_LIMITS`, `APP_PASSWORD`, `PUBLIC_URL`, `IRON_DATA_DIR`, `IRON_WEB_DIST`, `HOST`, `PORT`, `CORS_ORIGINS`, `API_DOCS`.

## Docker

Multi-stage `Dockerfile` (Node 20 Vite build + Python 3.11 FastAPI runtime), `IRON_DATA_DIR=/data`, `CMD ["iron-ai-web"]`, healthcheck on `/api/health`.
