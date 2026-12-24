# AGENTS.md

Repository rules for AI coding agents working in **Iron AI**. For subsystem architecture notes, read [CLAUDE.md](CLAUDE.md).

## Working Style

- **Work from a queue.** Treat all work as a queue of todos. Append new tweaks or corrections rather than dropping in-flight work.
- **Mistakes are instruction gaps.** Identify the gap in instructions or tests that allowed a mistake and fix it.
- **YAGNI.** Keep changes focused and proportional to the problem.
- **Fresh-eyes review.** Before finishing non-trivial changes, run a fresh-eyes review to check for bugs, regressions, and documentation drift.

## Commands & Style

- `make install` — create `.venv`, install Python + Node deps and pre-commit hooks.
- `make dev` — API (`:8000`) + Vite (`:5173`).
- `make test` — `pytest tests/ -v`, then `cd web && npm test`.
- **Formatting:** Black (`line-length = 100`, `target-version = py311`).
- **Commits:** [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) (`feat`, `fix`, `refactor`, `docs`, `style`, `test`, `chore`).

## Documentation Sync Rule

Keep docs in sync with code in the same commit/PR:

| Area changed | Docs to check and update |
|---|---|
| Env vars, defaults, startup checks (`iron_ai/config.py`, `api/server.py`) | `.env.example`, `README.md`, `CLAUDE.md` |
| Navigation, UI pages or controls (`web/src/App.tsx`, `web/src/nav.ts`, `web/src/pages/**`) | `README.md`, `CLAUDE.md` |
| API routes, SSE sentinels, LLM tools, chat limits (`api/routers/**`, `lookup_tools.py`, `backends/**`, `budget.py`) | `CLAUDE.md`, `README.md`, `.env.example` |
| Strength analytics, state, insights, HEVY sync (`hevy_sync.py`, `lifting/**`) | `CLAUDE.md`, `README.md` |
| Docker & compose (`Dockerfile`, `docker-compose.yml`) | `README.md`, `CLAUDE.md` |

`tests/test_docs_sync.py` runs as part of `make test` to catch structural drift in env vars, `CHAT_LIMITS` keys, navigation tabs, and local doc links.
