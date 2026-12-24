# Iron AI

An AI-powered **strength & hypertrophy coaching app** built directly around the **HEVY v1 API** — featuring bidirectional HEVY routine sync, normalized exercise/set analytics, muscle-group volume tracking, lift progression charts, and a multi-provider AI strength coach.

> Forked from [Strides AI](https://github.com/RichardJTorres/strides-ai)'s platform shell (bounded chat turns, prompt caching, multi-provider LLM backends, memories, daily readiness, and local SQLite persistence) and redesigned from the ground up for weightlifting.

---

## Features

- **Bidirectional HEVY v1 Integration**
  - Pulls workouts (with full pagination and incremental `/v1/workouts/events` updates + deletes), exercise templates (primary & secondary muscle groups, equipment), routine folders, and routines.
  - Pushes new or updated routines directly back to HEVY (`POST /v1/routines`, `PUT /v1/routines/{id}`) from the Routines UI or after approving a coach proposal in Chat.
- **Strength-Native AI Coach**
  - Reads your deterministic **Strength Training State** (4w vs. 8w hard sets, tonnage, RPE, push/pull & quad/posterior balance, top tracked lifts, and fatigue flags), active HEVY routines, daily readiness, profile, and persistent memories.
  - 7 strength lookup tools: `search_workouts`, `get_workout_detail`, `get_exercise_history`, `get_muscle_volume`, `get_routines`, `get_prs`, and `search_exercise_templates`.
  - **Safe Routine Proposals**: The coach proposes routine creations or edits via `propose_routine_change` (validated against synced HEVY template IDs) and renders a before/after diff card in chat with an **Approve & Push to HEVY** button.
  - Supports **Claude**, **Gemini**, **OpenAI / ChatGPT**, and local **Ollama**.
- **Workouts & Single-Session Deep Dive**
  - Inspect every exercise, warm-up vs. working set, weight, reps, RPE, estimated 1RM (exact for 1-rep singles; Epley for 2–12 reps), supersets, and HEVY notes.
  - Add session RPE & coaching notes (preserved across HEVY re-syncs) and run cached LLM Deep Dive reports.
- **Strength Analytics & AI Insights**
  - **Muscle Volume**: Weekly hard sets by muscle group with primary (1.0) + secondary (0.5) credit toggle and push/pull + quad/posterior balance ratios.
  - **Lift Progression**: Searchable exercise picker plotting estimated 1RM and top set weight over time.
  - **Volume & Effort**: Weekly tonnage, weekly sessions, and session RPE trends.
  - **Personal Records**: Tracked e1RM and top-session volume PRs linked directly to the workout.
  - **AI Insights**: Cached coaching digest comparing your last 4 weeks against your prior 8 weeks.

---

## Quick Start

### Prerequisites
- Python 3.11+ and Node.js 20+
- A [Hevy Pro](https://hevy.com/settings?developer) API key (`HEVY_API_KEY`)
- At least one LLM provider key (`ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OPENAI_API_KEY`) or a running local [Ollama](https://ollama.com) instance

### Local Setup

```bash
git clone https://github.com/RichardJTorres/iron-ai.git
cd iron-ai
cp .env.example .env
# Edit .env with HEVY_API_KEY and your LLM API key
make install
make dev
```

Open `http://localhost:5173` (FastAPI runs on `:8000`, Vite proxies `/api` and `/uploads`).

---

## Configuration

See [`.env.example`](.env.example) for all environment variables:

| Variable | Required | Default | Description |
|---|---|---|---|
| `HEVY_API_KEY` | For sync | `""` | HEVY Pro developer API key (`hevy.com/settings?developer`) |
| `TIMEZONE` | No | host local | IANA timezone (e.g. `America/Los_Angeles`) for workout `local_date` |
| `PROVIDER` | No | `claude` | Default LLM provider (`claude`, `gemini`, `openai`, `ollama`) |
| `ANTHROPIC_API_KEY` | If Claude | `""` | Anthropic API key |
| `CLAUDE_MODEL` | No | `claude-sonnet-4-6` | Default Claude model |
| `GEMINI_API_KEY` | If Gemini | `""` | Google Gemini API key |
| `GEMINI_MODEL` | No | `""` | Optional Gemini model override |
| `OPENAI_API_KEY` | If OpenAI | `""` | OpenAI API key |
| `OPENAI_MODEL` | No | `gpt-4o` | Default OpenAI model |
| `OLLAMA_HOST` | No | `http://localhost:11434` | Local Ollama server URL |
| `OLLAMA_MODEL` | No | `""` | Default Ollama model |
| `THINKING_EFFORT` | No | `medium` | Reasoning effort (`off`, `low`, `medium`, `high`) |
| `CHAT_LIMITS` | No | `{}` | JSON overrides for per-turn token/tool/deadline limits |
| `APP_PASSWORD` | No | `""` | Optional password gate for self-hosting |
| `PUBLIC_URL` | No | `""` | Public HTTPS URL (marks session cookie `Secure`) |
| `IRON_DATA_DIR` | No | `~/.iron_ai` | Directory storing `iron.db` and `uploads/` |
| `IRON_WEB_DIST` | No | `web/dist` | Path to built frontend static bundle |
| `HOST` / `PORT` | No | `0.0.0.0` / `8000` | Server bind address and port |
| `CORS_ORIGINS` | No | `http://localhost:5173` | Allowed cross-origin URLs (comma-separated) |
| `API_DOCS` | No | `false` | Expose `/docs`, `/redoc`, `/openapi.json` |

---

## Docker

```bash
cp .env.example .env
mkdir -p ./data
docker compose up --build -d
```

The single container serves both the FastAPI API and built React frontend on `http://127.0.0.1:8000` with SQLite persisted in `/data/iron.db`.

---

## Testing & Development

```bash
make test                    # pytest tests/ -v && cd web && npm test
cd web && npm run typecheck  # TypeScript check
cd web && npm run build      # Production Vite bundle
```

---

## Project Layout

```
iron_ai/
├── api/                 # FastAPI app, auth, SSE conversation coordinator, routers
│   └── routers/         # workouts, routines, analytics, sync, chat, profile, memories, readiness, settings, status, usage, history
├── backends/            # Claude, Gemini, OpenAI, Ollama providers + model profiles & pricing
├── db/                  # Normalized SQLite/SQLModel schema (workouts, sets, templates, routines, memories, readiness, usage)
├── lifting/             # Pure strength intelligence: analytics, StrengthTrainingState, principles, AI insights
├── hevy_client.py       # Bidirectional HEVY v1 HTTP client
├── hevy_sync.py         # Workout events sync, template sync, routine pull & push
├── hevy_analysis.py     # Exact 1RM / Epley estimation, session formatting, deep-dive prompts
├── routine_proposals.py # Validated coach routine proposal builder & diff generator
├── lookup_tools.py      # 7 read-only strength lookup tools for the LLM coach
├── coach.py             # Bounded ContextPrompt system prompt assembly
└── profile.py           # Shared + lifting athlete profile & proposal builder
web/src/
├── pages/               # Today, Chat (+ RoutineProposalCard), Workouts, Routines, Analytics, Profile, Memories, Settings (+ HevyConnection)
├── charts/              # Recharts cards (WeeklyBarCard, StackedBarCard, TimeSeriesLineCard)
└── ui/                  # Shared components, theme, units, formatters
```
